const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {spawn,spawnSync}=require('node:child_process');
const {createHash}=require('node:crypto');
const {createServer}=require('node:http');
const {tmpdir}=require('node:os');
const path=require('node:path');
// Real-browser acceptance: add an idea → assess → approve with a note → implemented, CSV export, stale-edit refusal.
(async()=>{
 const scratch=await fs.mkdtemp(path.join(tmpdir(),'owg-pipeline-'));
 const python=process.env.OWG_BROWSER_PYTHON||'python',base='http://127.0.0.1:8787';
 const axeSource=await fs.readFile(require.resolve('axe-core/axe.min.js'),'utf8');
 const server=spawn(python,['-m','uvicorn','process_logs_app:app','--app-dir','tests/browser','--host','127.0.0.1','--port','8787'],{
   env:{...process.env,OWG_BROWSER_TEST_DIR:scratch},stdio:['ignore','pipe','pipe']});
 let logs='',browser,spawnError;
 server.on('error',error=>{spawnError=error;});for(const pipe of [server.stdout,server.stderr])pipe.on('data',chunk=>{logs=(logs+chunk).slice(-8000);});
 try{
   let ready=false;for(let i=0;i<100;i++){
     if(spawnError)throw spawnError;if(server.exitCode!==null)throw new Error('Server exited: '+logs);
     try{await fs.access(path.join(scratch,'session.txt'));if((await fetch(base+'/')).ok){ready=true;break;}}catch{}
     await new Promise(resolve=>setTimeout(resolve,200));
   }if(!ready)throw new Error('Server not ready: '+logs);
   browser=await chromium.launch({...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}),headless:true,args:['--no-sandbox']});
   const context=await browser.newContext({acceptDownloads:true});
   const page=await context.newPage(),errors=[];
   page.on('pageerror',error=>errors.push(error.message));
   const session=(await fs.readFile(path.join(scratch,'session.txt'),'utf8')).trim();
   await page.goto(base+'/#session='+session);await page.locator('[role=tab][data-tab=evidence]').click();
   await page.locator('#owgPipelineCard').waitFor();
   await page.locator('#owgPipelineCounts').filter({hasText:'No ideas yet.'}).waitFor();

   // External AI proposal: select original evidence, review and add only an unassessed idea.
   const portable=spawnSync(python,['-c',"import sys,json;sys.path.insert(0,'tests');from test_ai_implementation_review import proposal;from test_ai_implementation_compact_inference import repetitive_sources;s=repetitive_sources();print(json.dumps({'source':s[0],'proposal':proposal(s)}))"],{encoding:'utf8'});
   assert.equal(portable.status,0,portable.stderr);
   const fixture=JSON.parse(portable.stdout),handoff=page.locator('#owgAiOpportunityHandoff');
   await handoff.locator(':scope > summary').click();
   await require('./implementation_delivery_study.cjs').exercise(page);
   // The delivery study intentionally leaves a fresh packet and returned proposal
   // installed in the ordinary editor. Clear both through its real input events
   // before asserting the independent first-workflow initial state.
   await handoff.getByLabel('Original workflow evidence JSON files (ordered as in the portable packet)',{exact:true}).setInputFiles([]);
   await handoff.getByLabel('External AI proposal JSON',{exact:true}).setInputFiles([]);
   const firstWorkflow=handoff.locator('#owgFirstWorkflowGuide');
   await firstWorkflow.getByText('1. Select work to understand',{exact:true}).waitFor();
   const firstPicker=handoff.locator('#owgImplementationEvidencePicker');
   await firstPicker.waitFor({state:'attached'});
   await firstWorkflow.getByRole('button',{name:'Open observed-work selector',exact:true}).click();
   await firstPicker.getByRole('button',{name:'Last 4 hours',exact:true}).click();
   const sincePreset=await firstPicker.getByLabel('Evidence window start (ISO 8601 with offset)',{exact:true}).inputValue();
   const untilPreset=await firstPicker.getByLabel('Evidence window end (ISO 8601 with offset)',{exact:true}).inputValue();
   assert.equal(Date.parse(untilPreset)-Date.parse(sincePreset),4*3600000);
   assert(await firstPicker.getByRole('button',{name:'Find local execution candidates',exact:true}).isEnabled());
   assert(await firstPicker.getByRole('button',{name:'Use selected executions (replace sources)',exact:true}).isDisabled());
   await firstPicker.getByLabel('Evidence window start (ISO 8601 with offset)',{exact:true}).fill('');
   await firstPicker.getByLabel('Evidence window end (ISO 8601 with offset)',{exact:true}).fill('');
   await firstPicker.locator(':scope > summary').click();
   // Earlier sectioned proposal compatibility uses the actual two local reviewers.
   {
     const cp=spawnSync(python,['-c',"import sys,json;sys.path.insert(0,'tests');from test_ai_implementation_compat import fixture;from test_ai_implementation_review import proposal;s,p,o,r=fixture();print(json.dumps({'source':s,'evidence_pin':p,'old':o,'review_pin':r,'new':proposal([s])}))"],{encoding:'utf8'});
     assert.equal(cp.status,0,cp.stderr);const c=JSON.parse(cp.stdout);
     const original=handoff.getByLabel('Original workflow evidence JSON files (ordered as in the portable packet)',{exact:true});
     await original.setInputFiles({name:'compat-source.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(c.source))});
     await handoff.getByRole('button',{name:'Prepare evidence packet',exact:true}).click();
     await handoff.getByText('Packet ready:',{exact:false}).waitFor();
     const panel=handoff.locator('#owgImplementationCompat');await panel.locator(':scope > summary').click();
     const prep=panel.getByRole('button',{name:'Prepare compatibility handoff',exact:true});assert(await prep.isDisabled());
     await panel.getByLabel('Original sectioned proposal JSON',{exact:true}).setInputFiles({name:'old.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(c.old))});
     await panel.getByLabel('Earlier evidence SHA-256',{exact:true}).fill(c.evidence_pin);
     await panel.getByLabel('Earlier sectioned review SHA-256',{exact:true}).fill(c.review_pin);
     await prep.click();await panel.getByText('Compatibility handoff ready.',{exact:false}).waitFor();
     await panel.getByLabel('Re-authored integrated proposal JSON',{exact:true}).setInputFiles({name:'new.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(c.new))});
     await panel.getByRole('button',{name:'Review re-authored proposal',exact:true}).click();
     await panel.getByText('Compatibility review complete.',{exact:false}).waitFor();
     await panel.getByText('1 of 2 original scoped citations retained.',{exact:false}).waitFor();
     const [d]=await Promise.all([page.waitForEvent('download'),panel.getByRole('button',{name:'Download compatibility review',exact:true}).click()]);
     const report=JSON.parse(await fs.readFile(await d.path(),'utf8'));
     assert.equal(report.section_reference_review.length,12);assert.equal(report.semantic_preservation_verified,false);
     await panel.getByRole('button',{name:'Use re-authored proposal for individual review',exact:true}).click();
     await handoff.getByLabel('Human-reviewed opportunity title',{exact:true}).fill('Reviewed compatibility candidate');
     await handoff.getByRole('button',{name:'Review exact proposal',exact:true}).click();
     await handoff.locator(':scope > [role="status"]').filter({hasText:'Structural review passed.'}).waitFor();
     assert((await handoff.textContent()).includes(report.integrated_proposal_sha256));
     assert(await handoff.getByRole('button',{name:'Create unassessed idea',exact:true}).isDisabled());
     await panel.getByLabel('Earlier evidence SHA-256',{exact:true}).fill('0'.repeat(64));
     assert(await panel.getByRole('button',{name:'Download compatibility review',exact:true}).isDisabled());
     assert(await handoff.getByRole('button',{name:'Create unassessed idea',exact:true}).isDisabled());
     await panel.locator(':scope > summary').click();await original.setInputFiles([]);
   }
   // A local checkpoint resumes the exact prepared source and reviewed draft,
   // but never restores a confirmation or a prepared skill.
   {
     const original=handoff.getByLabel('Original workflow evidence JSON files (ordered as in the portable packet)',{exact:true});
     const prop=handoff.getByLabel('External AI proposal JSON',{exact:true});
     const title=handoff.getByLabel('Human-reviewed opportunity title',{exact:true});
     const review=handoff.getByRole('button',{name:'Review exact proposal',exact:true});
     const create=handoff.getByRole('button',{name:'Create unassessed idea',exact:true});
     await original.setInputFiles({name:'checkpoint-source.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(fixture.source))});
     await handoff.getByRole('button',{name:'Prepare evidence packet',exact:true}).click();
     await handoff.getByText('Packet ready:',{exact:false}).waitFor();
     await prop.setInputFiles({name:'checkpoint-proposal.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(fixture.proposal))});
     await title.fill('Checkpoint candidate');await review.click();
     await handoff.locator(':scope > [role="status"]').filter({hasText:'Structural review passed.'}).waitFor();
     const checkpoint=handoff.locator('#owgImplementationCheckpoint');await checkpoint.locator(':scope > summary').click();
     const [d]=await Promise.all([page.waitForEvent('download'),checkpoint.getByRole('button',{name:'Download local workflow checkpoint',exact:true}).click()]);
     const raw=await fs.readFile(await d.path(),'utf8'),saved=JSON.parse(raw);
     assert.equal(saved.draft.title,'Checkpoint candidate');assert.equal(saved.packet_sha256,fixture.proposal.packet_sha256);
     await original.setInputFiles([]);await prop.setInputFiles([]);await title.fill('Do not replace on error');
     const file=checkpoint.getByLabel('Local workflow checkpoint JSON',{exact:true});
     const confirm=checkpoint.getByLabel('Replace the current evidence and draft inputs with this checkpoint',{exact:true});
     const restore=checkpoint.getByRole('button',{name:'Restore checkpoint inputs',exact:true});
     await file.setInputFiles({name:'tampered.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({...saved,packet_sha256:'0'.repeat(64)}))});
     assert(await restore.isDisabled());await confirm.check();await restore.click();
     await checkpoint.getByText('Original evidence packet changed; cannot resume.',{exact:true}).waitFor();
     assert.equal(await title.inputValue(),'Do not replace on error');
     await file.setInputFiles({name:'checkpoint.json',mimeType:'application/json',buffer:Buffer.from(raw)});
     await confirm.check();await restore.click();
     await checkpoint.getByText('Checkpoint restored.',{exact:false}).waitFor();
     assert.equal(await title.inputValue(),'Checkpoint candidate');assert(await create.isDisabled());
     assert(await handoff.getByRole('button',{name:'Start new shadow skill draft from reviewed proposal',exact:true}).isDisabled());
     await review.click();await handoff.locator(':scope > [role="status"]').filter({hasText:'Structural review passed.'}).waitFor();assert(await create.isDisabled());
     await checkpoint.locator(':scope > summary').click();await original.setInputFiles([]);await prop.setInputFiles([]);
   }
   // Direct selection uses original observed-run evidence GET responses. Intercept
   // just those two reads with an exact contract fixture; preparation is real API.
   const picker=handoff.locator('#owgImplementationEvidencePicker');
   const window={since:'2026-11-28T07:00:00.000Z',until:'2026-11-28T11:00:00.000Z'};
   const liveSource=structuredClone(fixture.source),eid=liveSource.executions[0].execution_id;
   const missing='execution:'+'c'.repeat(16);
   liveSource.selector={selection_mode:'explicit_executions',family_selection_is_ground_truth:false,selected_execution_count:1,execution_ids:[eid]};
   Object.assign(liveSource.provenance,{source:'canonical_local_event_store',requested_window:window,selected_execution_ids:[eid],source_limit_reached:true});
   const liveText=JSON.stringify(liveSource,null,2);let discoveryCalls=0,evidenceCalls=0,evidenceResponse=liveText;
   const familyPattern='**/v1/workflow-evidence/families?*',evidencePattern='**/v1/workflow-evidence?*';
   await page.route(familyPattern,async route=>{
     discoveryCalls++;const q=new URL(route.request().url()).searchParams;
     assert.equal(q.get('since'),window.since);assert.equal(q.get('until'),window.until);
     assert.equal(q.get('min_runs'),'1');assert.equal(q.get('limit'),'20');assert.equal(q.get('describe_executions'),'true');
     await route.fulfill({json:{format:liveSource.format,authoritative:false,family_grouping_is_navigation_only:true,requested_window:window,source_limit_reached:true,
       families_returned:1,families_total:2,families:[{family_key:'fixture',family_is_ground_truth:false,execution_count:2,executions:[{execution_id:eid,actor_kind:'human',started_at:window.since,observed:{apps:['Zendesk','Stripe'],titles:['Ticket 4821 refund'],duration_seconds:254}},{execution_id:missing,actor_kind:'agent',started_at:window.since}]}]}});
   });
   await page.route(evidencePattern,async route=>{
     evidenceCalls++;const q=new URL(route.request().url()).searchParams;
     assert.equal(q.get('since'),window.since);assert.equal(q.get('until'),window.until);
     assert.equal(q.get('include_canonical_evidence'),'true');assert.equal(q.get('max_runs'),'1');
     await route.fulfill({status:200,contentType:'application/json',body:evidenceResponse});
   });
   try{
     await picker.locator('summary').click();
     const find=picker.getByRole('button',{name:'Find local execution candidates',exact:true});
     const use=picker.getByRole('button',{name:'Use selected executions (replace sources)',exact:true});
     assert(await find.isDisabled());assert(await use.isDisabled());assert.equal(discoveryCalls+evidenceCalls,0);
     await picker.getByLabel('Evidence window start (ISO 8601 with offset)',{exact:true}).fill('2026-11-28T08:00:00+01:00');
     await picker.getByLabel('Evidence window end (ISO 8601 with offset)',{exact:true}).fill('2026-11-28T12:00:00+01:00');
     await find.click();await picker.getByText('Returned 1 of 2 candidate families;',{exact:false}).waitFor();assert(await use.isDisabled());
     await picker.getByText('4 min · Zendesk → Stripe · “Ticket 4821 refund”',{exact:false}).waitFor();
     await picker.getByRole('button',{name:'Add '+eid,exact:true}).click();
     await use.click();await picker.getByText('Original source loaded into the handoff below.',{exact:false}).waitFor();
     assert.equal(discoveryCalls,1);assert.equal(evidenceCalls,1);
     const [originalFile]=await Promise.all([page.waitForEvent('download'),picker.getByRole('button',{name:'Download last selected original evidence',exact:true}).click()]);
     assert.equal(await fs.readFile(await originalFile.path(),'utf8'),liveText);
     await handoff.getByRole('button',{name:'Prepare evidence packet',exact:true}).click();
     await handoff.getByText('Packet ready:',{exact:false}).waitFor();
     const [selectedPacket]=await Promise.all([page.waitForEvent('download'),handoff.getByRole('button',{name:'Download evidence packet',exact:true}).click()]);
     const expected=spawnSync(python,['-c',"import sys,json;from shared.ai_implementation_review import prepare;print(prepare([json.load(sys.stdin)])['packet_sha256'])"],{input:liveText,encoding:'utf8'});
     assert.equal(expected.status,0,expected.stderr);assert.equal(JSON.parse(await fs.readFile(await selectedPacket.path(),'utf8')).packet_sha256,expected.stdout.trim());
     const append=picker.getByRole('button',{name:'Append selected executions to sources',exact:true});
     await append.click();await picker.getByText('This exact original evidence file is already selected.',{exact:false}).waitFor();
     assert(await handoff.getByRole('button',{name:'Download evidence packet',exact:true}).isEnabled());
     const secondSource=structuredClone(liveSource);secondSource.provenance.source_limit_reached=false;
     evidenceResponse=JSON.stringify(secondSource,null,2);
     await append.click();await picker.getByText('Original source appended to the ordered handoff.',{exact:false}).waitFor();
     const inventory=handoff.locator('#owgImplementationSourceInventory');
     await inventory.getByText('Possible overlap: sources 1 and 2 share 1 execution IDs', {exact:false}).waitFor();
     assert(await handoff.getByRole('button',{name:'Download evidence packet',exact:true}).isDisabled());
     await handoff.getByRole('button',{name:'Remove evidence file 2',exact:true}).click();
     await inventory.getByText('1 sources; 1 execution occurrences;',{exact:false}).waitFor();
     await handoff.getByRole('button',{name:'Prepare evidence packet',exact:true}).click();
     await handoff.getByText('Packet ready:',{exact:false}).waitFor();
     evidenceResponse=liveText;
     await picker.getByLabel('Exact execution IDs (one per line or comma separated)',{exact:true}).fill(missing);
     await use.click();await picker.getByText('Returned evidence does not match every explicitly selected', {exact:false}).waitFor();
     // A refused replacement leaves the previously prepared packet available.
     assert(await handoff.getByRole('button',{name:'Download evidence packet',exact:true}).isEnabled());
     await picker.locator('summary').click();
   }finally{await page.unroute(familyPattern);await page.unroute(evidencePattern);}
   await handoff.getByLabel('Original workflow evidence JSON files (ordered as in the portable packet)',{exact:true}).setInputFiles({name:'evidence.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(fixture.source))});
   const prepButton=handoff.getByRole('button',{name:'Prepare evidence packet',exact:true});
   const packetDownload=handoff.getByRole('button',{name:'Download evidence packet',exact:true});
   const instructionsDownload=handoff.getByRole('button',{name:'Download AI instructions',exact:true});
   assert(await packetDownload.isDisabled());
   await prepButton.click();
   await handoff.getByText('Packet ready:',{exact:false}).waitFor();
   const [downloadedPacket]=await Promise.all([page.waitForEvent('download'),packetDownload.click()]);
   const packetText=await fs.readFile(await downloadedPacket.path(),'utf8');
   assert.equal(JSON.parse(packetText).packet_sha256,fixture.proposal.packet_sha256);
   const [downloadedGuide]=await Promise.all([page.waitForEvent('download'),instructionsDownload.click()]);
   const originalGuideText=await fs.readFile(await downloadedGuide.path(),'utf8');
   assert(originalGuideText.includes('Never invent references'));
   const [singleOriginal]=await Promise.all([page.waitForEvent('download'),firstWorkflow.getByRole('button',{name:'Download single-file original AI handoff',exact:true}).click()]);
   const singleOriginalText=await fs.readFile(await singleOriginal.path(),'utf8');
   assert(singleOriginalText.endsWith(packetText));assert(singleOriginalText.includes(originalGuideText));
   assert(singleOriginalText.includes('Evidence JSON UTF-8 bytes: '+Buffer.byteLength(packetText)+'\n'));
   const compactButton=handoff.getByRole('button',{name:'Download compact evidence packet',exact:true});
   const compactGuideButton=handoff.getByRole('button',{name:'Download compact AI instructions',exact:true});
   assert(await compactButton.isEnabled());assert(await compactGuideButton.isEnabled());
   const [compactFile]=await Promise.all([page.waitForEvent('download'),compactButton.click()]);
   const [compactGuideFile]=await Promise.all([page.waitForEvent('download'),compactGuideButton.click()]);
   const compactText=await fs.readFile(await compactFile.path(),'utf8');
   const compactGuideText=await fs.readFile(await compactGuideFile.path(),'utf8');
   assert.equal(JSON.parse(compactText).original_packet_sha256,fixture.proposal.packet_sha256);
   assert(compactGuideText.includes('copy original_packet_sha256'));
   const [singleCompact]=await Promise.all([page.waitForEvent('download'),firstWorkflow.getByRole('button',{name:'Download single-file compact AI handoff',exact:true}).click()]);
   const singleCompactText=await fs.readFile(await singleCompact.path(),'utf8');
   assert(singleCompactText.endsWith(compactText));assert(singleCompactText.includes(compactGuideText));
   const expandCheck=spawnSync(python,['-c',"import sys,json;from shared.ai_context_compaction import expand,canonical;v=json.load(sys.stdin);sys.stdout.buffer.write(canonical(expand(v,v['original_packet_sha256'])))"],{input:compactText,encoding:'utf8'});
   assert.equal(expandCheck.status,0,expandCheck.stderr);assert.equal(expandCheck.stdout,packetText);
   await handoff.getByLabel('Context byte budget',{exact:true}).selectOption('131072');
   assert(await packetDownload.isDisabled());assert(await compactButton.isDisabled());assert(await compactGuideButton.isDisabled());
   assert.equal(await firstWorkflow.getByRole('button',{name:'Download single-file original AI handoff',exact:true}).count(),0);
   await prepButton.click();
   await handoff.getByText('Packet ready:',{exact:false}).waitFor();
   // A shared packet supports multiple proposals; retain invalid and duplicate items.
   {
     const batch=handoff.locator('#owgImplementationBatch');await batch.locator(':scope > summary').click();
     const bad=structuredClone(fixture.proposal);bad.outcome.evidence_refs=['invented'];
     const distinct=structuredClone(fixture.proposal);distinct.title='Second implementation candidate';
     const proposals=[fixture.proposal,bad,distinct,fixture.proposal,null,bad];
     const batchFile=batch.getByLabel('Returned proposal array JSON (2 MiB max)',{exact:true});
     const reviewBatch=batch.getByRole('button',{name:'Review complete proposal batch',exact:true});
     assert(await reviewBatch.isDisabled());
     await batchFile.setInputFiles({name:'batch.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(proposals))});
     await reviewBatch.click();await batch.getByText('Batch review complete: 2 distinct structurally reviewed, 2 refused, 2 exact duplicates.',{exact:false}).waitFor();
     assert.equal(await batch.getByRole('button',{name:'Use item 2 for individual review',exact:true}).count(),0);
     assert.equal(await batch.getByRole('button',{name:'Use item 4 for individual review',exact:true}).count(),0);
     const [reportFile]=await Promise.all([page.waitForEvent('download'),batch.getByRole('button',{name:'Download complete batch review',exact:true}).click()]);
     const batchReport=JSON.parse(await fs.readFile(await reportFile.path(),'utf8'));
     assert.equal(batchReport.item_count,6);assert.equal(batchReport.portfolio_written,false);
     const planning=batch.locator('#owgImplementationPlanning');await planning.locator(':scope > summary').click();
     const preparePlan=planning.getByRole('button',{name:'Prepare planning worklist',exact:true,includeHidden:true});
     assert(await preparePlan.isDisabled());
     await planning.getByLabel('Planning currency code',{exact:true}).fill('SEK');await preparePlan.click();
     await planning.getByText('Planning worklist ready: 2 distinct reviewed candidates.',{exact:false}).waitFor();
     await planning.getByLabel('Assess item 1',{exact:true}).check();
     for(const [label,lo,hi] of [['Cases per month','60','120'],['Eligible share (0–1)','0.5','1'],['Net human minutes saved per eligible case','-6','12']]){
       await planning.getByLabel(label+' — low (item 1)',{exact:true}).fill(lo);
       await planning.getByLabel(label+' — high (item 1)',{exact:true}).fill(hi);
     }
     await planning.getByLabel('Reviewed basis and uncertainties (item 1)',{exact:true}).fill('Hypothetical bounds; measure the baseline independently.');
     const comparePlan=planning.getByRole('button',{name:'Compare reviewed scenarios',exact:true});assert(await comparePlan.isDisabled());
     await planning.getByLabel('I reviewed these assumptions and uncertainties',{exact:true}).check();
     await comparePlan.click();
     await planning.getByText('Planning comparison complete: 1 assessed of 2 distinct candidates; 6 returned items retained.',{exact:false}).waitFor();
     await planning.getByText('Modeled net human hours per month: -12 to 24 hours',{exact:true}).waitFor();
     await planning.getByText('Modeled monthly capacity value: Unknown SEK',{exact:true}).waitFor();
     const [planningDownload]=await Promise.all([page.waitForEvent('download'),planning.getByRole('button',{name:'Download planning review',exact:true}).click()]);
     const planningReport=JSON.parse(await fs.readFile(await planningDownload.path(),'utf8'));
     assert.equal(planningReport.portfolio_total,null);assert.equal(planningReport.batch_review_sha256,batchReport.batch_review_sha256);
     assert.equal(planningReport.shared_scoped_citations.length,1);
     const reconcile=planning.getByRole('button',{name:'Reconcile with saved portfolio',exact:true});
     assert(await reconcile.isEnabled());await reconcile.click();
     await planning.getByText('Portfolio reconciliation:',{exact:false}).waitFor();
     const [reconciliationDownload]=await Promise.all([page.waitForEvent('download'),planning.getByRole('button',{name:'Download portfolio reconciliation',exact:true}).click()]);
     const reconciliation=JSON.parse(await fs.readFile(await reconciliationDownload.path(),'utf8'));
     assert.equal(reconciliation.item_count,6);assert.equal(reconciliation.planning_review_sha256,planningReport.planning_review_sha256);
     assert.equal(reconciliation.portfolio_written,false);assert.equal(reconciliation.execution_authorized,false);
     assert.equal(reconciliation.items[1].mapping_status,'not_a_distinct_reviewed_candidate');
     await planning.getByLabel('Cases per month — low (item 1)',{exact:true}).fill('70');
     assert(await comparePlan.isDisabled());assert(await planning.getByRole('button',{name:'Download planning review',exact:true}).isDisabled());
     assert(await reconcile.isDisabled());assert(await planning.getByRole('button',{name:'Download portfolio reconciliation',exact:true}).isDisabled());
     await planning.locator(':scope > summary').click();
     await batch.getByRole('button',{name:'Use item 3 for individual review',exact:true}).click();
     await batch.getByText('Item 3 transferred to individual review.',{exact:false}).waitFor();
     await handoff.getByLabel('Human-reviewed opportunity title',{exact:true}).fill('Reviewed second candidate');
     await handoff.getByRole('button',{name:'Review exact proposal',exact:true}).click();
     await handoff.locator(':scope > [role="status"]').filter({hasText:'Structural review passed.'}).waitFor();
     assert((await handoff.textContent()).includes(batchReport.items[2].proposal_sha256));
     assert(await handoff.getByRole('button',{name:'Create unassessed idea',exact:true}).isDisabled());
     await batchFile.setInputFiles({name:'changed.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(proposals.slice().reverse()))});
     assert(await batch.getByRole('button',{name:'Download complete batch review',exact:true}).isDisabled());
     assert(await preparePlan.isDisabled());assert.equal(await planning.getByLabel('Assess item 1',{exact:true}).count(),0);
     assert(await handoff.getByRole('button',{name:'Create unassessed idea',exact:true}).isDisabled());
     await batch.locator(':scope > summary').click();
   }
   // Exercise actual dashboard -> local HTTP model -> cited proposal -> review.
   const modelAnswer={...fixture.proposal,author_model:'local-test:1'};let localCalls=0;
   const modelServer=createServer((req,res)=>{
     let body='';req.on('data',chunk=>{body+=chunk;});req.on('end',()=>{
       localCalls++;const payload=JSON.parse(body);
       assert.equal(req.url,'/v1/chat/completions');assert.equal(payload.model,'local-test:1');
       const context=JSON.parse(payload.messages[1].content);
       if(localCalls===1||localCalls===4)assert.equal(context.packet_sha256,fixture.proposal.packet_sha256);
       else {assert.equal(context.original_packet_sha256,fixture.proposal.packet_sha256);assert.equal(context.packet_skeleton.event_count,10);}
       res.writeHead(200,{'Content-Type':'application/json'});
       res.end(JSON.stringify({model:'local-test:1',choices:[{finish_reason:'stop',message:{role:'assistant',content:JSON.stringify(modelAnswer)}}],usage:{prompt_tokens:120,completion_tokens:30,total_tokens:150}}));
     });
   });
   await new Promise((resolve,reject)=>{modelServer.once('error',reject);modelServer.listen(0,'127.0.0.1',resolve);});
   try{
     const local=handoff.locator('#owgLocalImplementationModel');await local.locator(':scope > summary').click();
     await local.getByLabel('Local model ID',{exact:true}).fill('local-test:1');
     await local.getByLabel('Local model port',{exact:true}).fill(String(modelServer.address().port));
     const gen=local.getByRole('button',{name:'Generate with local model',exact:true});
     assert(await gen.isDisabled());
     await local.getByLabel('I authorize sending the selected evidence to this configured loopback model service',{exact:true}).check();
     await gen.click();
     await local.getByText('Local model draft ready:',{exact:false}).waitFor();
     assert.equal(localCalls,1);assert(await gen.isDisabled());
     const [receiptFile]=await Promise.all([page.waitForEvent('download'),local.getByRole('button',{name:'Download local model receipt',exact:true}).click()]);
     const originalReceipt=JSON.parse(await fs.readFile(await receiptFile.path(),'utf8'));
     assert.equal(originalReceipt.usage.total_tokens,150);assert.equal(originalReceipt.context_representation,'original');
     await local.getByLabel('Model evidence representation',{exact:true}).selectOption('compact');
     assert(await gen.isDisabled());
     await local.getByLabel('I authorize sending the selected evidence to this configured loopback model service',{exact:true}).check();
     await gen.click();await local.getByText('Local model draft ready:',{exact:false}).waitFor();
     assert.equal(localCalls,2);
     const [compactReceiptFile]=await Promise.all([page.waitForEvent('download'),local.getByRole('button',{name:'Download local model receipt',exact:true}).click()]);
     const compactReceipt=JSON.parse(await fs.readFile(await compactReceiptFile.path(),'utf8'));
     assert.equal(compactReceipt.context_representation,'compact');
     assert(compactReceipt.transmitted_context_bytes<originalReceipt.transmitted_context_bytes);
     assert.equal(compactReceipt.packet_sha256,originalReceipt.packet_sha256);assert.equal(compactReceipt.token_savings_verified,false);
     const trial=local.locator('#owgContextTrial');await trial.locator('summary').click();
     const runTrial=trial.getByRole('button',{name:'Run paired context experiment',exact:true});
     assert(await runTrial.isDisabled());
     await trial.getByLabel('Paired experiment order',{exact:true}).selectOption('compact-first');
     await trial.getByLabel('I explicitly authorize both local model requests for this experiment',{exact:true}).check();
     await runTrial.click();
     await trial.getByText('Paired context experiment complete: 2 of 2', {exact:false}).waitFor();
     assert.equal(localCalls,4);assert(await runTrial.isDisabled());
     const [trialFile]=await Promise.all([page.waitForEvent('download'),trial.getByRole('button',{name:'Download complete context trial',exact:true}).click()]);
     const trialReport=JSON.parse(await fs.readFile(await trialFile.path(),'utf8'));
     assert.equal(trialReport.packet_sha256,compactReceipt.packet_sha256);
     assert.deepEqual(trialReport.attempts.map(x=>x.representation),['compact','original']);
     assert.equal(trialReport.original_minus_compact.total_tokens,0);assert.equal(trialReport.token_savings_verified,false);
     const [trialProposal]=await Promise.all([page.waitForEvent('download'),trial.getByRole('button',{name:'Download compact trial proposal',exact:true}).click()]);
     assert.equal(JSON.parse(await fs.readFile(await trialProposal.path(),'utf8')).packet_sha256,fixture.proposal.packet_sha256);
     await trial.getByLabel('Paired experiment order',{exact:true}).selectOption('original-first');
     assert(await runTrial.isDisabled());assert(await trial.getByRole('button',{name:'Download complete context trial',exact:true}).isDisabled());
     await local.getByRole('button',{name:'Use generated proposal for review',exact:true}).click();
     await handoff.getByLabel('Human-reviewed opportunity title',{exact:true}).fill('Local model draft');
     await handoff.getByRole('button',{name:'Review exact proposal',exact:true}).click();
     await handoff.locator(':scope > [role="status"]').filter({hasText:'Structural review passed.'}).waitFor();
     assert(await handoff.getByRole('button',{name:'Create unassessed idea',exact:true}).isDisabled());
     // Direct exact transfer to the native shadow renderer, no intermediate file export.
     const stageButton=handoff.getByRole('button',{name:'Start new shadow skill draft from reviewed proposal',exact:true});
     assert(await stageButton.isEnabled());
     await stageButton.click();
     const transferred=page.locator('#owgNativeSkillDownload');
     await transferred.getByText('Evidence and proposal transferred.',{exact:false}).waitFor();
     const transferredDraft=transferred.getByLabel('Editable human-reviewed skill draft JSON',{exact:true});
     const transferredConfirm=transferred.getByLabel('I inspected both rendered files and confirm download for isolated shadow testing only',{exact:true});
     const transferredDownload=transferred.getByRole('button',{name:'Download exact shadow skill ZIP',exact:true});
     assert.equal(JSON.parse(await transferredDraft.inputValue()).instructions,'');
     assert(await transferredDownload.isDisabled());assert(await transferredConfirm.isDisabled());
     await transferredDraft.fill(JSON.stringify({name:'customer-follow-up',description:'Draft customer follow-up',option_index:0,
       instructions:'Draft a reply from synthetic cases only.',tool_mappings:{},
       source_verification:'Check independent fixture status.',test_plan:'Run frozen normal and exception cases.',
       escalation:'Stop on missing facts.',rollback:'Remove staged skill and discard drafts.',review_note:'Human reviewed against the proposal.'}));
     const [transferPreview]=await Promise.all([
       page.waitForResponse(r=>r.url().endsWith('/native-skill-download/preview')),
       transferred.getByRole('button',{name:'Preview reviewed shadow skill',exact:true}).click()]);
     assert.equal(transferPreview.status(),200);
     const transferValue=await transferPreview.json();
     assert.equal(transferValue.manifest.packet_sha256,compactReceipt.packet_sha256);
     assert.equal(transferValue.manifest.proposal_sha256,compactReceipt.proposal_sha256);
     assert.equal(transferValue.execution_authorized,false);
     assert(await transferredDownload.isDisabled());
     await transferredConfirm.check();
     assert(await transferredDownload.isEnabled());
     await stageButton.click();
     await transferred.getByText('Evidence and proposal transferred.',{exact:false}).waitFor();
     assert(await transferredDownload.isDisabled());assert.equal(await transferredConfirm.isChecked(),false);
     assert.equal(JSON.parse(await transferredDraft.inputValue()).instructions,'');
     await transferred.locator(':scope > summary').click();
     // The existing manual import path remains available, and clears approval.
   }finally{await new Promise(resolve=>modelServer.close(resolve));}
   // External model chat output can be pasted directly, then passes the same structural review.
   const inspector=handoff.locator('#owgProposalInspector');
   await inspector.locator(':scope > summary').click();
   await inspector.getByLabel('Paste proposal JSON',{exact:true}).fill(JSON.stringify(fixture.proposal));
   await inspector.getByRole('button',{name:'Use pasted proposal for review',exact:true}).click();
   await handoff.getByLabel('Human-reviewed opportunity title',{exact:true}).fill('Reviewed AI opportunity');
   await handoff.getByLabel('Human-reviewed opportunity details',{exact:true}).fill('Resolve business rules before implementation.');
   const reviewButton=handoff.getByRole('button',{name:'Review exact proposal',exact:true});
   const createButton=handoff.getByRole('button',{name:'Create unassessed idea',exact:true});
   await reviewButton.click();
   await handoff.locator(':scope > [role="status"]').filter({hasText:'Structural review passed.'}).waitFor();
   assert(await createButton.isDisabled());
   await inspector.getByRole('heading',{name:fixture.proposal.title,exact:true}).waitFor();
   const reviewedDownload=inspector.getByRole('button',{name:'Download exact reviewed proposal',exact:true});
   const [exactProposal]=await Promise.all([page.waitForEvent('download'),reviewedDownload.click()]);
   assert.equal(await fs.readFile(await exactProposal.path(),'utf8'),JSON.stringify(fixture.proposal));
   await handoff.getByLabel('I reviewed the original proposal and want to create an unassessed idea only',{exact:true}).check();
   assert(await createButton.isEnabled());
   await handoff.getByLabel('Human-reviewed opportunity title',{exact:true}).fill('Reviewed AI opportunity changed');
   assert(await createButton.isDisabled());
   assert(await reviewedDownload.isDisabled());
   await reviewButton.click();
   await handoff.locator(':scope > [role="status"]').filter({hasText:'Structural review passed.'}).waitFor();
   await handoff.getByLabel('I reviewed the original proposal and want to create an unassessed idea only',{exact:true}).check();
   await createButton.click();
   await handoff.getByText('Unassessed idea created:',{exact:false}).waitFor();
   await page.getByRole('button',{name:'Open idea Reviewed AI opportunity changed',exact:true}).waitFor();
   // Creating the idea leaves the same exact review usable for a skill draft.
   assert(await createButton.isDisabled());
   assert(await handoff.getByRole('button',{name:'Start new shadow skill draft from reviewed proposal',exact:true}).isEnabled());
   assert(await handoff.locator('#owgFirstWorkflowGuide').getByRole('button',{name:'Go to shadow skill draft',exact:true}).isVisible());
   const imported=await page.evaluate(async()=>(await(await fetch('/v1/automation-pipeline')).json()).ideas);
   assert.equal(imported.length,1);assert.equal(imported[0].state,'idea');assert.equal(imported[0].assessment,null);
   assert.equal(imported[0].execution_authorized,false);assert.equal(imported[0].ai_proposal_handoff.structural_review_only,true);
   assert.equal(imported[0].proposal_review.evidence_sha256,imported[0].ai_proposal_handoff.packet_sha256);
   await page.evaluate(async id=>{const r=await fetch('/v1/automation-pipeline/'+id+'/delete',{method:'POST'});if(!r.ok)throw Error(await r.text());},imported[0].idea_id);
   await handoff.locator(':scope > summary').click();
   await page.locator('#owgPipelineRefresh').click();
   await page.locator('#owgPipelineCounts').filter({hasText:'No ideas yet.'}).waitFor();

   {
   // Stage a reviewed shadow skill using the actual portable proposal contract.
   const portable=spawnSync(python,['-c',"import json;from tests.test_native_skill_download_routes import inputs;print(json.dumps(inputs()))"],{encoding:'utf8'});
   assert.equal(portable.status,0,portable.stderr);
   const fixture=JSON.parse(portable.stdout),skills=page.locator('#owgNativeSkillDownload');
   await skills.locator(':scope > summary').click();
   await skills.getByLabel('Original skill evidence JSON files',{exact:true}).setInputFiles({name:'evidence.json',mimeType:'application/json',buffer:Buffer.from(fixture.sources[0])});
   await skills.getByLabel('Original external AI skill proposal JSON',{exact:true}).setInputFiles({name:'proposal.json',mimeType:'application/json',buffer:Buffer.from(fixture.proposal)});
   const draft=skills.getByLabel('Editable human-reviewed skill draft JSON',{exact:true});
   const editor=skills.locator('#owgGuidedSkillDraft'),spec=JSON.parse(fixture.draft);
   await editor.locator(':scope > summary').click();
   await editor.getByRole('button',{name:'Open guided skill editor',exact:true}).click();
   for(const [key,label] of [['name','Skill name'],['description','Short description'],['instructions','Reviewed procedure'],['source_verification','Independent source verification'],['test_plan','Held-out shadow tests'],['escalation','Escalation and exceptions'],['rollback','Rollback plan'],['review_note','Human review note']])
     await editor.getByLabel(label,{exact:true}).fill(spec[key]);
   assert.deepEqual(JSON.parse(await draft.inputValue()),spec);
   const [draftDownload]=await Promise.all([page.waitForEvent('download'),skills.getByRole('button',{name:'Download editable skill draft JSON',exact:true}).click()]);
   assert.deepEqual(JSON.parse(await fs.readFile(await draftDownload.path(),'utf8')),spec);
   const preview=skills.getByRole('button',{name:'Preview reviewed shadow skill',exact:true});
   const downloadSkill=skills.getByRole('button',{name:'Download exact shadow skill ZIP',exact:true});
   await preview.click();
   await skills.getByText('Inspect both complete rendered files.',{exact:false}).waitFor();
   assert(await downloadSkill.isDisabled());
   await skills.getByLabel('I inspected both rendered files and confirm download for isolated shadow testing only',{exact:true}).check();
   assert(await downloadSkill.isEnabled());
   await editor.getByLabel('Human review note',{exact:true}).fill(spec.review_note+' Rechecked.');
   assert(await downloadSkill.isDisabled());
   await draft.fill(fixture.draft+' ');
   assert(await editor.getByLabel('Skill name',{exact:true}).count()===0);
   await preview.click();
   await skills.getByText('Inspect both complete rendered files.',{exact:false}).waitFor();
   await skills.getByLabel('I inspected both rendered files and confirm download for isolated shadow testing only',{exact:true}).check();
   const [skillDownload,skillResponse]=await Promise.all([page.waitForEvent('download'),page.waitForResponse(r=>r.url().endsWith('/native-skill-download/archive')),downloadSkill.click()]);
   assert.equal(skillResponse.status(),200);
   const skillBytes=await fs.readFile(await skillDownload.path());
   assert.equal(createHash('sha256').update(skillBytes).digest('hex'),skillResponse.headers()['x-owg-archive-sha256']);
   const skillPath=path.join(scratch,'reviewed-skill.zip');await fs.writeFile(skillPath,skillBytes);
   const checked=spawnSync(python,['-c',"import sys,tempfile;from zipfile import ZipFile;from shared.ai_skill_stage import verify;d=tempfile.mkdtemp();ZipFile(sys.argv[1]).extractall(d);assert verify(d,sys.argv[2])['exact_staged_files_verified']",skillPath,skillResponse.headers()['x-owg-package-sha256']],{encoding:'utf8'});
   assert.equal(checked.status,0,checked.stderr);
   await skills.locator(':scope > summary').click();
   }

   // Exact budget frontier uses real local revisions and is read-only.
   const frontierIds=await page.evaluate(async()=>{
     const base='/v1/automation-pipeline',headers={'Content-Type':'application/json'},ids=[];
     for(const [title,amount] of [['Frontier A',10],['Frontier B',20]]){
       const r=await fetch(base,{method:'POST',headers,body:JSON.stringify({title})});
       if(!r.ok)throw Error(await r.text());const idea=await r.json();ids.push(idea.idea_id);
       const plan=await fetch(base+'/'+idea.idea_id+'/planning',{method:'POST',headers,body:JSON.stringify({expected_revision:idea.revision,budget:{amount,currency:'SEK',basis:'estimate'}})});
       if(!plan.ok)throw Error(await plan.text());
     }return ids;
   });
   await page.locator('#owgPipelineBudgetScenario').click();
   await page.locator('#owgBudgetCurrency').fill('SEK');
   await page.locator('#owgBudgetLimit').fill('20');
   await page.getByLabel('Select Frontier A',{exact:true}).check();
   await page.getByLabel('Priority points for Frontier A',{exact:true}).fill('30');
   await page.getByLabel('Select Frontier B',{exact:true}).check();
   await page.getByLabel('Priority points for Frontier B',{exact:true}).fill('50');
   await page.locator('#owgBudgetFrontier').check();
   await page.locator('#owgBudgetFrontierTargets').fill('30,50,80');
   await page.locator('#owgBudgetFrontierCheckpoints').fill('0,10,20,30');
   await page.getByRole('button',{name:'Create editable alternate preference profile'}).click();
   await page.locator('#owgBudgetPreferenceProfiles').fill(JSON.stringify([{label:'Finance',priorities:{[frontierIds[0]]:100,[frontierIds[1]]:0}}]));
   await page.getByRole('button',{name:'Evaluate exact portfolio combinations'}).click();
   await page.locator('#owgBudgetFrontierResult').getByRole('heading',{name:'Budget checkpoint sensitivity'}).waitFor();
   const [frontierDownload]=await Promise.all([page.waitForEvent('download'),page.getByRole('button',{name:'Download scenario report'}).click()]);
   const frontierReport=JSON.parse(await fs.readFile(await frontierDownload.path(),'utf8'));
   assert.equal(frontierReport.cost_end,'low');
   assert.equal(frontierReport.frontier_review.maximum_priority_at_current_budget,50);
   assert.equal(Number(frontierReport.frontier_review.priority_targets[2].least_cost_portfolio.additional_budget_required),10);
   assert.equal(frontierReport.frontier_review.preference_review.minimax_regret_portfolio.selected_idea_ids[0],frontierIds[0]);
   assert.equal(frontierReport.frontier_review.budget_checkpoints[3].best_portfolio.priority_points,80);
   await page.locator('#owgBudgetFrontierTargets').fill('80');
   assert(await page.getByRole('button',{name:'Download scenario report'}).isDisabled());
   await page.evaluate(async ids=>{for(const id of ids){const r=await fetch('/v1/automation-pipeline/'+id+'/delete',{method:'POST'});if(!r.ok)throw Error(await r.text());}},frontierIds);
   await page.locator('#owgPipelineRefresh').click();
   await page.locator('#owgPipelineCounts').filter({hasText:'No ideas yet.'}).waitFor();
   await page.locator('#owgPipelineTitle').fill('Copy approved prices into renewals');
   await page.locator('#owgPipelineSource').selectOption('process_catalog');await page.locator('#owgPipelineReference').fill('Renewals r3');
   await page.locator('#owgPipelineAdd').click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Idea added.'}).waitFor();
   const campaign=page.locator('#owgImplementationCampaign');
   await campaign.locator(':scope > summary').click();
   const loadCampaignInventory=campaign.getByRole('button',{name:'Load current portfolio for campaign',exact:true});
   const compareCampaign=campaign.getByRole('button',{name:'Compare campaign with current portfolio',exact:true});
   assert(await compareCampaign.isDisabled());
   await loadCampaignInventory.click();
   await campaign.getByText('1 saved ideas loaded.',{exact:false}).waitFor();
   await campaign.getByLabel('Campaign scope or department label',{exact:true}).fill('Renewals');
   await campaign.getByLabel('Business objective',{exact:true}).fill('Reduce manual price copying');
   await campaign.getByLabel('Success criteria and measurement plan',{exact:true}).fill('Review quality and human minutes before and after');
   await campaign.getByLabel('Copy approved prices into renewals',{exact:false}).check();
   await campaign.getByRole('button',{name:'Freeze selected campaign baseline',exact:true}).click();
   await campaign.getByText('Campaign baseline frozen locally.',{exact:false}).waitFor();
   const [campaignFile]=await Promise.all([page.waitForEvent('download'),campaign.getByRole('button',{name:'Download campaign baseline',exact:true}).click()]);
   const campaignBaseline=JSON.parse(await fs.readFile(await campaignFile.path(),'utf8'));
   assert.equal(campaignBaseline.baseline.length,1);assert.equal(campaignBaseline.baseline[0].state,'idea');
   await compareCampaign.click();
   await campaign.getByText('0 missing; 0 changed revisions; 0 revision conflicts; 0 waiting on dependencies.',{exact:true}).waitFor();
   const outcomes=campaign.locator('#owgCampaignOutcomes');
   await outcomes.locator(':scope > summary').click();
   await outcomes.getByRole('button',{name:'Review campaign measurement readiness',exact:true}).click();
   await outcomes.getByText('Campaign outcome readiness reviewed.',{exact:true}).waitFor();
   const [outcomesFile]=await Promise.all([page.waitForEvent('download'),outcomes.getByRole('button',{name:'Download campaign outcome readiness',exact:true}).click()]);
   const outcomeReport=JSON.parse(await fs.readFile(await outcomesFile.path(),'utf8'));
   assert.equal(outcomeReport.items[0].status,'not_recorded_implemented');
   assert.equal(outcomeReport.items[0].measurement_readiness,null);
   assert.equal(outcomeReport.portfolio_savings_summed,false);
   assert.equal(outcomeReport.atomic_snapshot_verified,false);
   await outcomes.locator(':scope > summary').click();
   await campaign.locator(':scope > summary').click();
   await page.getByRole('button',{name:'Move to Assessing'}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Moved to Assessing.'}).waitFor();
   assert.equal(await page.getByRole('button',{name:'Move to Approved'}).count(),1);
   await page.getByRole('button',{name:'Move to Approved'}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'assess the idea before approving it'}).waitFor();

   for(const key of ['rules_based','structured_inputs','process_stability','digital_inputs','low_exception_rate'])
     await page.locator('#owgPipelineQ_'+key).selectOption('4');
   await page.locator('#owgPipelineCases').fill('300');await page.locator('#owgPipelineMinutes').fill('10');await page.locator('#owgPipelineShare').fill('50');
   await page.locator('#owgPipelineAssess').click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Assessment saved.'}).waitFor();
   assert.match(await page.locator('#owgPipelineDetail').textContent(),/Ease 75\/100 · 25 modeled hours per month · Quick win/);
   assert.match(await page.locator('#owgPipelineList').textContent(),/Quick win/);
   await campaign.locator(':scope > summary').click();
   assert(await compareCampaign.isDisabled());
   await outcomes.locator(':scope > summary').click();
   assert(await outcomes.getByRole('button',{name:'Download campaign outcome readiness',exact:true}).isDisabled());
   assert(await outcomes.getByRole('button',{name:'Review campaign measurement readiness',exact:true}).isDisabled());
   await outcomes.locator(':scope > summary').click();
   await loadCampaignInventory.click();
   await campaign.getByText('1 saved ideas loaded.',{exact:false}).waitFor();
   await compareCampaign.click();
   await campaign.getByText('0 missing; 1 changed revisions; 0 revision conflicts; 0 waiting on dependencies.',{exact:true}).waitFor();
   const [campaignReportFile]=await Promise.all([page.waitForEvent('download'),campaign.getByRole('button',{name:'Download campaign review',exact:true}).click()]);
   const campaignReport=JSON.parse(await fs.readFile(await campaignReportFile.path(),'utf8'));
   assert.deepEqual(campaignReport.campaign,campaignBaseline);assert.equal(campaignReport.items[0].current.state,'assessing');
   assert.equal(campaignReport.goal_achievement_verified,false);assert.equal(campaignReport.portfolio_written,false);
   await campaign.locator(':scope > summary').click();

   await page.locator('#owgPipelineSearch').fill('RENEWALS r3');
   await page.locator('#owgPipelineViewCount').filter({hasText:'1 shown of 1'}).waitFor();
   await page.locator('#owgPipelineQuadrant').selectOption('unassessed');
   await page.getByText('No ideas in this view.',{exact:true}).waitFor();
   await page.locator('#owgPipelineViewCount').filter({hasText:'0 shown of 1'}).waitFor();
   await page.locator('#owgPipelineReset').click();
   await page.locator('#owgPipelineViewCount').filter({hasText:'1 shown of 1'}).waitFor();
   assert.equal(await page.locator('#owgPipelineSearch').inputValue(),'');
   await page.locator('#owgPipelineSort').selectOption('impact');
   assert.equal(await page.getByRole('button',{name:'Open idea Copy approved prices into renewals'}).count(),1);

   const plannedIds=await page.evaluate(async()=>{
     const ids=[];
     for(const [title,owner,team,quarter] of [['Quarterly audit','Ada','Finance','2031-Q4'],['Queue reviews','Ada','Ops','2031-Q3']]){
       const planPath='/v1/automation-pipeline',headers={'Content-Type':'application/json'};
       const created=await fetch(planPath,{method:'POST',headers,body:JSON.stringify({title})});
       if(!created.ok)throw new Error(await created.text());
       const {idea_id,revision}=await created.json();ids.push(idea_id);
       const planned=await fetch(planPath+'/'+idea_id+'/planning',{method:'POST',headers,
         body:JSON.stringify({expected_revision:revision,owner,team,target_quarter:quarter})});
       if(!planned.ok)throw new Error(await planned.text());
     }
     return ids;
   });
   await page.locator('#owgPipelineRefresh').click();
   await page.locator('#owgPipelineViewCount').filter({hasText:'3 shown of 3'}).waitFor();
   // Resource planner uses explicit durations and capacity, not modeled hours.
   const beforePlanning=await page.evaluate(async()=>(await(await fetch('/v1/automation-pipeline')).json()).ideas.map(i=>[i.idea_id,i.revision,i.state]));
   await page.locator('#owgPipelineResourceSchedule').click();
   const scheduleRoot=page.locator('#owgPipelineResourceScheduleResult');
   await scheduleRoot.getByRole('heading',{name:'Resource-constrained implementation planning'}).waitFor();
   for(const [title,days] of [['Quarterly audit','3'],['Queue reviews','4']]){
     await scheduleRoot.getByRole('checkbox',{name:'Schedule '+title,exact:true}).check();
     await scheduleRoot.getByRole('textbox',{name:'Resource pool for '+title,exact:true}).fill('team');
     await scheduleRoot.getByRole('spinbutton',{name:'Duration days for '+title,exact:true}).fill(days);
     await scheduleRoot.getByRole('spinbutton',{name:'Resource units for '+title,exact:true}).fill('1');
   }
   await scheduleRoot.getByRole('spinbutton',{name:'Deadline day for Quarterly audit',exact:true}).fill('7');
   await scheduleRoot.getByRole('spinbutton',{name:'Deadline day for Queue reviews',exact:true}).fill('4');
   await page.locator('#owgCapacityPools').fill('{"team":1}');
   await page.locator('#owgCapacityAlternatives').fill('[{"label":"Two resources","capacities":{"team":2}}]');
   await page.locator('#owgCapacityPrepare').click();
   const reviewed=JSON.parse(await page.locator('#owgCapacityReviewed').inputValue());
   assert.equal(reviewed.tasks.length,2);
   assert.equal(await page.locator('#owgCapacityRun').isEnabled(),true);
   await page.locator('#owgCapacityPools').fill('{"team":2}');
   assert.equal(await page.locator('#owgCapacityRun').isDisabled(),true);
   await page.locator('#owgCapacityPools').fill('{"team":1}');
   await page.locator('#owgCapacityPrepare').click();
   await page.locator('#owgCapacityRun').click();
   await scheduleRoot.getByRole('heading',{name:'Resource capacity comparison'}).waitFor();
   await scheduleRoot.getByText('Two resources schedule and resource load',{exact:true}).click();
   await scheduleRoot.getByRole('group',{name:'Relative planning-day timeline for Two resources'}).waitFor();
   const [scheduleDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#owgCapacityDownload').click()]);
   const scheduleReport=JSON.parse(await fs.readFile(await scheduleDownload.path(),'utf8'));
   assert.deepEqual(scheduleReport.scenarios.map(s=>s.makespan_days),[7,4]);
   assert(scheduleReport.scenarios.every(s=>s.optimization.optimal_makespan_proven));
   assert.equal(scheduleReport.execution_authorized,false);
   assert.equal(scheduleReport.portfolio_modified,false);
   const deadlinePanel=scheduleRoot.locator('#owgDeadlineSchedule');
   await deadlinePanel.locator(':scope > summary').click();
   const windows=deadlinePanel.locator('#owgDependencyDeadlineWindows');
   await windows.locator(':scope > summary').click();
   await windows.locator('#owgDependencyWindowsRun').click();
   await windows.getByRole('table',{name:'Dependency deadline windows',exact:true}).waitFor();
   const [windowsDownload]=await Promise.all([page.waitForEvent('download'),windows.getByRole('button',{name:'Download dependency windows JSON'}).click()]);
   const windowReport=JSON.parse(await fs.readFile(await windowsDownload.path(),'utf8'));
   assert.equal(windowReport.source_scenario_sha256,scheduleReport.scenario_sha256);
   assert.equal(windowReport.all_deadlines_feasible_without_resources,true);
   assert.equal(windowReport.resource_feasibility_established,false);
   assert.equal(windowReport.execution_authorized,false);
   assert.equal(windowReport.rows.length,scheduleReport.selected_ideas.length);
   await deadlinePanel.getByRole('spinbutton',{name:'Deadline weight for Queue reviews',exact:true}).fill('5');
   await deadlinePanel.locator('#owgDeadlineConfirm').check();
   await deadlinePanel.locator('#owgDeadlineRun').click();
   await deadlinePanel.locator('#owgDeadlineStatus').filter({hasText:'Deadline-first schedules reviewed'}).waitFor();
   const [deadlineDownload]=await Promise.all([page.waitForEvent('download'),deadlinePanel.locator('#owgDeadlineDownload').click()]);
   const deadlineReport=JSON.parse(await fs.readFile(await deadlineDownload.path(),'utf8'));
   assert.deepEqual(deadlineReport.scenarios.map(s=>s.objective),[[0,0,7],[0,0,4]]);
   assert.ok(deadlineReport.scenarios.every(s=>s.optimality_proven&&s.all_declared_deadlines_met));
   assert.equal(deadlineReport.source_scenario_sha256,scheduleReport.scenario_sha256);
   assert.equal(deadlineReport.execution_authorized,false);
   await deadlinePanel.getByRole('spinbutton',{name:'Deadline weight for Queue reviews',exact:true}).fill('6');
   assert.ok(await deadlinePanel.locator('#owgDeadlineDownload').isDisabled());
   assert.equal(await deadlinePanel.locator('#owgDeadlineResult').textContent(),'');
   await deadlinePanel.locator(':scope > summary').click();
   const afterPlanning=await page.evaluate(async()=>(await(await fetch('/v1/automation-pipeline')).json()).ideas.map(i=>[i.idea_id,i.revision,i.state]));
   assert.deepEqual(afterPlanning,beforePlanning);
   await page.addScriptTag({content:axeSource});
   const scheduleAudit=await page.evaluate(async()=>window.axe.run(document.querySelector('#owgPipelineResourceScheduleResult'),{
     runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},resultTypes:['violations']}));
   assert.deepEqual(scheduleAudit.violations.map(v=>v.id),[]);
   const scheduleViewport=page.viewportSize();await page.setViewportSize({width:390,height:844});
   assert.equal(await page.evaluate(()=>document.body.scrollWidth>window.innerWidth),false);
   await page.setViewportSize(scheduleViewport);
   await page.locator('#owgPipelineRefresh').click();
   await scheduleRoot.getByText('Resource plan cleared; reload the portfolio before preparing another scenario.').waitFor();
   assert.equal(await page.locator('#owgCapacityDownload').count(),0);
   await page.locator('#owgPipelinePlanningFilters summary').click();
   await page.locator('#owgPipelineView_owner').selectOption({label:'Ada'});
   await page.locator('#owgPipelineView_team').selectOption({label:'Finance'});
   await page.locator('#owgPipelineView_target_quarter').selectOption({label:'2031-Q4'});
   await page.locator('#owgPipelineViewCount').filter({hasText:'1 shown of 3'}).waitFor();
   assert.match(await page.locator('#owgPipelineList').textContent(),/Quarterly audit.*Ada.*Finance.*2031-Q4/);
   const shortlistJson=page.locator('#owgPipelineShortlistJson');
   const [shortlist]=await Promise.all([page.waitForEvent('download'),shortlistJson.click()]);
   const packet=JSON.parse(await fs.readFile(await shortlist.path(),'utf8'));
   assert.deepEqual(packet.scope.planning,{owner:'Ada',team:'Finance',target_quarter:'2031-Q4'});
   assert.deepEqual(packet.ideas.map(i=>[i.idea_id,i.title,i.revision]),[[plannedIds[0],'Quarterly audit',2]]);
   assert.equal(packet.selected_state_ideas,3);
   const [shortlistSheet]=await Promise.all([page.waitForEvent('download'),page.locator('#owgPipelineShortlistCsv').click()]);
   const shortlistText=await fs.readFile(await shortlistSheet.path(),'utf8');
   assert.match(shortlistText,/Quarterly audit,idea,Ada,Finance,2031-Q4/);assert.doesNotMatch(shortlistText,/Queue reviews/);
   await page.locator('#owgPipelineFilter').selectOption('assessing');
   await page.locator('#owgPipelineViewCount').filter({hasText:'0 shown of 1'}).waitFor();
   assert.equal(await shortlistJson.isDisabled(),true);
   assert.match(await page.locator('#owgPipelineView_team option:checked').textContent(),/Finance/);
   for(const id of plannedIds)await page.evaluate(async id=>{
     const deleted=await fetch('/v1/automation-pipeline/'+id+'/delete',{method:'POST'});
     if(!deleted.ok)throw new Error(await deleted.text());
   },id);
   await page.locator('#owgPipelineReset').click();
   await page.locator('#owgPipelineViewCount').filter({hasText:'1 shown of 1'}).waitFor();
   assert.equal(await page.locator('#owgPipelineView_team').inputValue(),'');

   const comparisonIds=await page.evaluate(async()=>{
     const ids=[];
     for(let n=1;n<=4;n++){
       const response=await fetch('/v1/automation-pipeline',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:'Comparison '+n})});
       if(!response.ok)throw new Error('Comparison fixture failed');ids.push((await response.json()).idea_id);
     }
     return ids;
   });
   await page.locator('#owgPipelineReset').click();
   await page.locator('#owgPipelineViewCount').filter({hasText:'5 shown of 5'}).waitFor();
   const firstCompare=page.getByRole('checkbox',{name:'Compare idea Copy approved prices into renewals',exact:true});
   await firstCompare.focus();await page.keyboard.press('Space');
   assert.equal(await firstCompare.isChecked(),true);
   assert.equal(await firstCompare.evaluate(el=>document.activeElement===el),true,'keyboard focus stays on the selected idea after rerender');
   for(let n=1;n<=3;n++)await page.getByRole('checkbox',{name:'Compare idea Comparison '+n,exact:true}).check();
   assert.equal(await page.getByRole('checkbox',{name:'Compare idea Comparison 4',exact:true}).isDisabled(),true);
   const comparison=page.locator('#owgPipelineComparisonTable');
   assert.match(await comparison.textContent(),/Modeled hours \/ month25Not assessed/);
   assert.match(await comparison.textContent(),/Compliance review declared neededNoNot assessed/);
   await page.evaluate(async id=>{
     const response=await fetch('/v1/automation-pipeline/'+id+'/transition',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({to:'assessing',expected_revision:1})});
     if(!response.ok)throw new Error('Comparison revision fixture failed');
   },comparisonIds[0]);
   await page.locator('#owgPipelineRefresh').click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Opportunities refreshed.'}).waitFor();
   const states=await comparison.locator('tbody tr').filter({has:page.getByRole('rowheader',{name:'State',exact:true})}).locator('td').allTextContents();
   assert.equal(states[1],'Assessing','refresh updates the selected saved state');
   const revisions=await comparison.locator('tbody tr').filter({has:page.getByRole('rowheader',{name:'Saved revision',exact:true})}).locator('td').allTextContents();
   assert.equal(revisions[1],'2','refresh updates the selected saved revision');
   await page.locator('#owgPipelineSearch').fill('renewals');
   assert.equal(await comparison.locator('thead th').count(),5,'hidden selected ideas remain in explicit comparison');
   await page.addScriptTag({content:axeSource});
   const comparisonAudit=await page.evaluate(async()=>window.axe.run(document.querySelector('#owgPipelineComparison'),{
     runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},resultTypes:['violations']}));
   assert.deepEqual(comparisonAudit.violations.map(v=>v.id),[]);
   const previousViewport=page.viewportSize();await page.setViewportSize({width:390,height:844});
   assert.equal(await page.evaluate(()=>document.body.scrollWidth>window.innerWidth),false,'no phone-width page overflow with comparison visible');
   await page.setViewportSize(previousViewport);
   await page.locator('#owgPipelineCompareClear').click();
   assert.equal(await page.locator('#owgPipelineComparisonTable').count(),0);
   for(const id of comparisonIds)await page.evaluate(async id=>{const response=await fetch('/v1/automation-pipeline/'+encodeURIComponent(id)+'/delete',{method:'POST'});if(!response.ok)throw new Error('Comparison cleanup failed');},id);
   await page.locator('#owgPipelineReset').click();
   await page.locator('#owgPipelineViewCount').filter({hasText:'1 shown of 1'}).waitFor();

   // A second tab edits the same idea; the stale page must be refused, not overwrite it.
   const ideaId=(await (await page.evaluate(async()=>{const r=await fetch('/v1/automation-pipeline');return r.json();})).ideas[0]).idea_id;
   await page.evaluate(async id=>{const r=await fetch('/v1/automation-pipeline/'+id);const idea=await r.json();
     await fetch('/v1/automation-pipeline/'+id+'/transition',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({to:'on_hold',expected_revision:idea.revision})});},ideaId);
   await page.locator('#owgPipelineNote').fill('Owner agreed');
   await page.getByRole('button',{name:'Move to Approved'}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'reload it before editing'}).waitFor();
   await page.getByRole('button',{name:'Open idea Copy approved prices into renewals'}).click();
   await page.getByRole('button',{name:'Move to Assessing'}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Moved to Assessing.'}).waitFor();
   await page.locator('#owgPipelineNote').fill('Owner agreed');
   await page.getByRole('button',{name:'Move to Approved'}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Moved to Approved.'}).waitFor();
   const history=await page.locator('#owgPipelineDetail ol').textContent();
   assert.match(history,/Idea.*Assessing.*On hold.*Assessing.*Approved.*Owner agreed/s);
   assert.match(history,/Approved without a shadow evaluation\./);
   assert.match(await page.locator('#owgPipelineCard').textContent(),/nothing is run, built or sent/);

   const [csv]=await Promise.all([page.waitForEvent('download'),page.locator('#owgPipelineCsv').click()]);
   const text=await fs.readFile(await csv.path(),'utf8');
   assert.match(text,/^idea_id,title,state,/);assert.match(text,/Copy approved prices into renewals,approved,process_catalog,Renewals r3,75,25\.0,quick_win/);

   // Reassessment must invalidate the old approval and prevent implementation
   // until the new assumptions have been reviewed. Inspect both saved bases.
   assert.match(await page.locator('#owgPipelineDetail').textContent(),/Saving an assessment clears this approval/);
   await page.locator('#owgPipelineMinutes').fill('1');
   await page.locator('#owgPipelineAssess').click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Approval cleared; review the new assessment.'}).waitFor();
   assert.match(await page.locator('#owgPipelineDetail').textContent(),/State: Assessing/);
   assert.equal(await page.getByRole('button',{name:'Move to Implemented'}).count(),0);
   const bases=page.locator('#owgPipelineDetail ol details');
   await bases.last().locator('summary').click();
   assert.match(await bases.last().textContent(),/Saved assessment: 300 cases\/month × 1 minutes × 50% eligible/);
   assert.match(await bases.last().textContent(),/Previous assessment: 300 cases\/month × 10 minutes × 50% eligible/);
   await page.locator('#owgPipelineNote').fill('Re-reviewed lower estimate');
   await page.getByRole('button',{name:'Move to Approved'}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Moved to Approved.'}).waitFor();
   await page.getByRole('button',{name:'Move to Implemented'}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Moved to Implemented.'}).waitFor();
   assert.equal(await page.locator('#owgPipelineAssess').count(),0);
   const implemented=await page.evaluate(async id=>(await fetch('/v1/automation-pipeline/'+id)).json(),ideaId);
   assert.equal(implemented.execution_authorized,false);
   assert.equal(implemented.history.filter(h=>h.state==='approved').at(-1).assessment.minutes_per_case,1);


   // A portfolio handoff audit is an explicit bounded GET-only review.
   // An implemented state without an export is not a verified handoff.
   let portfolioWrites=0;
   const observePortfolio=request=>{
     if(request.method()!=='GET'&&/\/v1\/automation-pipeline/.test(request.url()))
       portfolioWrites++;
   };
   page.on('request',observePortfolio);
   await page.locator('#owgPipelinePortfolioAudit').focus();
   await page.keyboard.press('Enter');
   await page.locator('#owgPipelinePortfolioAuditStatus')
     .filter({hasText:'1 reviewed of 1 eligible'}).waitFor();
   assert.match(await page.locator('#owgPipelinePortfolioAuditResults tbody').textContent(),
     /No recorded project.*Export a reviewed project first/s);
   const [emptyPortfolioDownload]=await Promise.all([
     page.waitForEvent('download'),
     page.locator('#owgPipelinePortfolioAuditDownload').click()
   ]);
   const emptyPortfolio=JSON.parse(await fs.readFile(await emptyPortfolioDownload.path(),'utf8'));
   assert.equal(emptyPortfolio.format,'openworkgraph.portfolio-handoff-review.v1');
   assert.equal(emptyPortfolio.complete_coverage,false);
   assert.equal(emptyPortfolio.items[0].status,'no_export');
   assert.equal(emptyPortfolio.items[0].project_id,null);
   assert.equal(emptyPortfolio.execution_authorized,false);
   assert.equal(emptyPortfolio.source_read_authorized,false);
   assert.equal(portfolioWrites,0);
   await page.locator('#owgPipelinePortfolioAuditResults')
     .getByRole('button',{name:'Open opportunity Copy approved prices into renewals'}).click();
   await page.locator('#owgPipelineDetail h3')
     .filter({hasText:'Copy approved prices into renewals'}).waitFor();
   page.off('request',observePortfolio);

   await page.locator('#owgPipelineFilter').selectOption('rejected');
   await page.locator('#owgPipelineList').getByText('No ideas in this view.').waitFor();
   await page.locator('#owgPipelineFilter').selectOption('');

   const audit=await page.evaluate(async()=>window.axe.run(document.querySelector('#owgPipelineCard'),{
     runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},resultTypes:['violations']}));
   assert.deepEqual(audit.violations.map(v=>v.id+': '+v.nodes[0].target.join(' ')),[],'pipeline card WCAG violations');

   page.once('dialog',dialog=>dialog.accept());await page.locator('#owgPipelineDelete').click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Idea deleted.'}).waitFor();
   await page.locator('#owgPipelineCounts').filter({hasText:'No ideas yet.'}).waitFor();


   // Catalog → idea → pinned source navigation. Unsaved editor changes must
   // never become the source of a saved-process opportunity.
   const saved=await page.evaluate(async()=>{
     const model={goal:'Review the selected renewal',baseline_source:'user_declared',baseline_coverage:'user_declared_design',baseline_path:['Review'],
       activities:[{id:'review',label:'Review'}],transitions:[],entry_activity_id:'review',terminal_activity_ids:['review'],
       outcome_expectations:[{terminal_activity_id:'review',operation:'github_pr_merged',user_confirmed:true}]};
     return (await fetch('/v1/process-catalog',{method:'POST',headers:{'Content-Type':'application/json'},
       body:JSON.stringify({workflow_id:'renewal_review',title:'Saved renewal review',process_model:model,user_confirmed:true,expected_revision:0})})).json();
   });
   await page.getByRole('button',{name:'Load saved designs',exact:true}).click();
   await page.locator('#owgCatalogList').getByRole('button',{name:'Saved renewal review · r1',exact:true}).click();
   await page.getByRole('textbox',{name:'Business goal',exact:true}).fill('UNSAVED goal must stay outside the idea');
   await page.getByRole('button',{name:'Add saved revision to automation pipeline',exact:true}).click();
   await page.locator('#owgPipelineDetail h3').filter({hasText:'Saved renewal review'}).waitFor();
   await page.locator('#owgPipelineProcessStatus').filter({hasText:'Current saved revision'}).waitFor();
   // A process-linked idea offers a shadow evaluation upload; nothing is attached yet.
   const shadow=page.locator('#owgPipelineShadow');
   assert.match(await shadow.textContent(),/No shadow evaluation yet/);
   assert.equal(await shadow.locator('#owgPipelineShadowFile').getAttribute('accept'),'application/json,.json');
   await shadow.locator('#owgPipelineShadowAttach').click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Choose a shadow evaluation report first.'}).waitFor();
   assert.match(await page.locator('#owgPipelineDetail').textContent(),/Review the selected renewal/);
   assert.doesNotMatch(await page.locator('#owgPipelineDetail').textContent(),/UNSAVED/);
   const linked=(await page.evaluate(async()=> (await fetch('/v1/automation-pipeline')).json())).ideas[0];
   assert.deepEqual(linked.process_reference,{workflow_id:saved.workflow_id,revision:1,content_sha256:saved.content_sha256});
   // Reopen exactly r1 (explicitly discard the unsaved editor draft).
   page.once('dialog',dialog=>dialog.accept());
   await page.getByRole('button',{name:'Open linked saved process',exact:true}).click();
   await page.locator('#owgCatalogStatus').filter({hasText:'Opened immutable revision 1.'}).waitFor();
   assert.equal(await page.getByRole('textbox',{name:'Business goal',exact:true}).inputValue(),'Review the selected renewal');
   // Resume an exact saved design and focus the human assessment without
   // creating a project or reading a provider.
   let guidedWrites=0;
   page.on('request',request=>{if(request.method()!=='GET'&&
     /(agent-project|source-check-export|project-reports)/.test(request.url()))guidedWrites++;});
   await page.locator('#owgPipelineJourney').click();
   const journeyStages=page.locator('#owgPipelineJourneyStages');
   await journeyStages.waitFor();
   assert.equal(await journeyStages.locator('li').count(),8,'eight ordered journey stages');
   assert.equal(await journeyStages.locator('li[aria-current="step"]').count()<=1,true,'at most one next step');
   assert.match(await page.locator('#owgPipelineJourneyBaseline').textContent(),/Automation \(reported, not verified\).*not a measured saving/s);
   assert.match(await page.locator('#owgPipelineJourneyTimeline').textContent(),/approval not yet · first project not yet .*not implementation effort/);
   const guide=page.locator('#owgPipelineJourneyGuide');
   const pilotReadiness=page.locator('#owgPipelinePilotReadiness');
   await pilotReadiness.waitFor();
   assert.equal(await pilotReadiness.locator('li').count(),4,'four live journey prerequisites');
   assert.match(await pilotReadiness.textContent(),/Agent handoff remains unauthorized/);
   assert.equal(await pilotReadiness.locator('li[data-reviewable="false"]').count()>0,true,
     'unknown or incomplete pilot evidence must remain visibly blocked');

   await guide.getByRole('heading',{name:'Resume this evidence-to-implementation journey'}).waitFor();
   assert(await guide.locator('#owgPipelineJourneyExport').isDisabled());
   assert(await guide.locator('#owgPipelineJourneyOpenProcess').isEnabled());
   // Source-stage navigation is a real, keyboard-operable local UI action, not a grant.
   const sourceWorkspace=guide.locator('#owgPipelineJourneyOpenSourceWorkspace');
   await sourceWorkspace.focus();
   await page.keyboard.press('Enter');
   assert.equal(await page.evaluate(()=>document.activeElement?.id),'owgEventLogCard');
   await guide.locator('#owgPipelineJourneyGuideStatus')
     .filter({hasText:'No source read, approval or execution was authorized.'}).waitFor();
   assert.match(await guide.locator('#owgPipelineJourneyGuideStatus').textContent(),
     /absent, changed or unverified|current at the last journey check/);
   assert.equal(guidedWrites,0);

   page.once('dialog',dialog=>dialog.accept());
   await guide.locator('#owgPipelineJourneyOpenProcess').click();
   await guide.locator('#owgPipelineJourneyGuideStatus').filter({hasText:'Requested exact linked revision 1'}).waitFor();
   await guide.locator('#owgPipelineJourneyReviewIdea').click();
   assert.equal(await page.evaluate(()=>document.activeElement?.id),'owgPipelineAssess');
   assert.equal(guidedWrites,0);
   assert(await page.locator('#owgPipelineProjectDownload').isDisabled());
   await page.getByRole('button',{name:'Move to Assessing',exact:true}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Moved to Assessing.'}).waitFor();
   for(const key of ['rules_based','structured_inputs','process_stability','digital_inputs','low_exception_rate'])
     await page.locator('#owgPipelineQ_'+key).selectOption('4');
   await page.locator('#owgPipelineCases').fill('300');await page.locator('#owgPipelineMinutes').fill('10');await page.locator('#owgPipelineShare').fill('50');
   await page.locator('#owgPipelineAssess').click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Assessment saved.'}).waitFor();
   await page.getByRole('button',{name:'Move to Approved',exact:true}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Moved to Approved.'}).waitFor();
   // A delayed journey from an earlier idea view must not populate a newly
   // opened detail view or re-enable its stale navigation controls.
   // The new view loads its own journey, so both requests are held and released in order.
   const heldJourneys=[];let releaseJourney,releaseNewJourney;
   const journeyHeld=new Promise(resolve=>{releaseJourney=resolve;}),newJourneyHeld=new Promise(resolve=>{releaseNewJourney=resolve;});
   await page.route('**/v1/automation-pipeline/*/journey',route=>{heldJourneys.push(route);(heldJourneys.length===1?releaseJourney:releaseNewJourney)();});
   await page.evaluate(()=>{document.getElementById('owgPipelineJourney').dataset.oldView='yes';});
   await page.locator('#owgPipelineJourney').click();await journeyHeld;
   await page.evaluate(id=>window.dispatchEvent(new CustomEvent('owg-pipeline-open',{detail:{idea_id:id}})),linked.idea_id);
   await page.waitForFunction(()=>document.getElementById('owgPipelineJourney')?.dataset.oldView!=='yes');
   await newJourneyHeld;
   const staleResponse=page.waitForResponse(r=>r.url().endsWith('/'+linked.idea_id+'/journey'));
   await heldJourneys[0].continue();await (await staleResponse).finished();await page.waitForTimeout(200);
   assert.equal(await page.locator('#owgPipelineJourneyGuide').count(),0,'superseded journey cannot restore controls');
   await heldJourneys[1].continue();await page.unroute('**/v1/automation-pipeline/*/journey');
   await guide.waitFor();
   const linkedBeforeExport=await page.evaluate(async id=>(await fetch('/v1/automation-pipeline/'+id)).json(),linked.idea_id);
   await page.locator('#owgPipelineJourney').click();
   await guide.locator('#owgPipelineJourneyExport').waitFor();
   // Approved without shadow evidence: the guide points at the upload, and following it writes nothing.
   await guide.locator('#owgPipelineJourneyShadow').click();
   assert.equal(await page.evaluate(()=>document.activeElement?.id),'owgPipelineShadowFile');
   assert.equal(guidedWrites,0);
   assert(await guide.locator('#owgPipelineJourneyExport').isEnabled());
   await guide.locator('#owgPipelineJourneyExport').click();
   assert.equal(await page.evaluate(()=>document.activeElement?.id),'owgPipelineProjectDownload');
   assert.equal(guidedWrites,0,'navigation must not export an agent project');
   const [projectDownload,projectResponse]=await Promise.all([
     page.waitForEvent('download'),
     page.waitForResponse(r=>r.url().endsWith('/'+linked.idea_id+'/agent-project')&&r.request().method()==='POST'),
     page.locator('#owgPipelineProjectDownload').click()
   ]);
   assert.equal(projectResponse.status(),200);
   const zipPath=await projectDownload.path();const zipBytes=await fs.readFile(zipPath);
   assert.equal(createHash('sha256').update(zipBytes).digest('hex'),projectResponse.headers()['x-owg-archive-sha256']);
   const inspected=spawnSync(python,['-c',`
import json,sys,zipfile,hashlib
with zipfile.ZipFile(sys.argv[1]) as z:
 spec=json.loads(z.read('workflow.spec.json'));manifest=json.loads(z.read('opportunity.lineage.json'))
 assert spec['execution_authorization'] is False and spec['live_business_tools']==[]
 assert manifest['spec_sha256']==hashlib.sha256(json.dumps(spec,sort_keys=True,allow_nan=False).encode()).hexdigest()
 print(json.dumps({"manifest":manifest,"spec":spec}))
`,zipPath],{encoding:'utf8'});
   assert.equal(inspected.status,0,inspected.stderr);
   const {manifest,spec:exportedSpec}=JSON.parse(inspected.stdout);
   assert.equal(manifest.idea_id,linked.idea_id);assert.equal(manifest.idea_revision,linkedBeforeExport.revision);
   assert.deepEqual(manifest.process_reference,linked.process_reference);
   assert.equal(manifest.project_id,projectResponse.headers()['x-owg-project-id']);
   await page.locator('#owgPipelineProjects').getByRole('status').filter({hasText:'Project downloaded.'}).waitFor();
   await page.locator('#owgPipelineProjects li').filter({hasText:'current idea revision'}).waitFor();
   const archiveFile=page.locator('#owgPipelineArchiveReviewFile');
   await archiveFile.setInputFiles({name:'original.zip',mimeType:'application/zip',buffer:zipBytes});
   await page.getByRole('button',{name:'Verify original project ZIP',exact:true}).click();
   await page.getByText('Exact retained project ZIP matches',{exact:false}).waitFor();
   await page.getByText('generated files match the complete release inventory',{exact:false}).waitFor();
   await archiveFile.setInputFiles({name:'changed.zip',mimeType:'application/zip',buffer:Buffer.concat([zipBytes,Buffer.from(' ')])});
   await page.getByRole('button',{name:'Verify original project ZIP',exact:true}).click();
   await page.getByText('archive does not match one retained project export for this idea',{exact:false}).waitFor();
   const [sameProject]=await Promise.all([page.waitForEvent('download'),page.locator('#owgPipelineProjectDownload').click()]);
   assert.deepEqual(await fs.readFile(await sameProject.path()),zipBytes);
   await page.locator('#owgPipelineProjects').getByRole('status').filter({hasText:'Project downloaded.'}).waitFor();
   const recorded=await page.evaluate(async id=>(await fetch('/v1/automation-pipeline/'+id+'/projects')).json(),linked.idea_id);
   assert.equal(recorded.projects.length,1);assert.equal(recorded.deployment_verified,false);

   // Reuse actual saved-process/approved-idea/recorded-project backend data
   // in the portfolio inbox, not synthetic fixtures or a new export.
   let inboxWrites=0;
   const observeInbox=request=>{
     if(request.method()!=='GET'&&/\/v1\/automation-pipeline/.test(request.url()))
       inboxWrites++;
   };
   page.on('request',observeInbox);
   await page.locator('#owgPipelinePortfolioAudit').focus();
   await page.keyboard.press('Enter');
   await page.locator('#owgPipelinePortfolioAuditStatus')
     .filter({hasText:'1 reviewed of 1 eligible'}).waitFor();
   assert.match(await page.locator('#owgPipelinePortfolioAuditResults tbody').textContent(),
     /Review required.*execution and business outcomes unverified/s);
   const [inboxDownload]=await Promise.all([
     page.waitForEvent('download'),
     page.locator('#owgPipelinePortfolioAuditDownload').click()
   ]);
   const inbox=JSON.parse(await fs.readFile(await inboxDownload.path(),'utf8'));
   assert.equal(inbox.complete_coverage,true,'all loaded journeys checked, not outcomes verified');
   assert.equal(inbox.items[0].project_id,manifest.project_id);
   assert.equal(inbox.items[0].spec_sha256,manifest.spec_sha256);
   assert.equal(inbox.items[0].archive_sha256,projectResponse.headers()['x-owg-archive-sha256']);
   assert(inbox.items[0].blockers.includes('execution_and_business_outcomes_unverified'));
   assert.equal(inbox.verified_business_outcomes,false);
   assert(!JSON.stringify(inbox).includes('PRIVATE_RAW_CASE_VALUE'));
   assert(!JSON.stringify(inbox).includes('owg:r:'));
   assert.equal(inboxWrites,0,'inbox review and download must only GET');

   // A state refresh invalidates an in-flight inbox request; late responses
   // cannot recreate old navigation controls.
   let heldInboxRoute,releaseInbox;
   const inboxHeld=new Promise(resolve=>{releaseInbox=resolve;});
   await page.route('**/v1/automation-pipeline/*/journey',route=>{
     heldInboxRoute=route;releaseInbox();
   });
   await page.locator('#owgPipelinePortfolioAudit').click();
   await inboxHeld;
   await page.locator('#owgPipelineFilter').selectOption('rejected');
   await page.locator('#owgPipelinePortfolioAuditResults tbody tr').waitFor({state:'detached'});
   await heldInboxRoute.continue();
   await page.unroute('**/v1/automation-pipeline/*/journey');
   assert.equal(await page.locator('#owgPipelinePortfolioAuditResults tbody tr').count(),0,
     'late portfolio response must not revive invalidated evidence');
   await page.locator('#owgPipelineFilter').selectOption('');
   await page.locator('#owgPipelinePortfolioAudit').click();
   await page.locator('#owgPipelinePortfolioAuditStatus')
     .filter({hasText:'1 reviewed of 1 eligible'}).waitFor();
   await page.locator('#owgPipelinePortfolioAuditResults')
     .getByRole('button',{name:/Open exact project review for Saved renewal review/}).click();
   await page.locator('#owgPipelineJourneyProject').waitFor();
   assert.equal(await page.locator('#owgPipelineJourneyProject').inputValue(),manifest.project_id);
   assert.match(await page.locator('#owgPipelineJourneyReadiness').textContent(),/Handoff review/);
   const inboxAudit=await page.evaluate(async()=>window.axe.run(
     document.querySelector('#owgPipelinePortfolioAuditSection'),{
       runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},
       resultTypes:['violations']}));
   assert.deepEqual(inboxAudit.violations.map(v=>v.id),[]);
   assert.equal(inboxWrites,0,'navigation is GET-only, not approval or execution');
   page.off('request',observeInbox);

   // Navigate into the exact selected project's existing read-only report and
   // source-check forms. The latter still requires fresh explicit consent.
   await page.locator('#owgPipelineJourney').click();
   await page.locator('#owgPipelineJourneyProject').selectOption(manifest.project_id);
   // Explicit, bounded review packet is reconstructed from persisted references,
   // not an approval or a new source/provider read. It never includes raw case data.
   const writesBeforePacket=guidedWrites;
   const [handoffDownload]=await Promise.all([
     page.waitForEvent('download'),
     page.locator('#owgPipelineJourneyReviewPacket').click()
   ]);
   assert.equal(handoffDownload.suggestedFilename(),'owg-evidence-handoff-review.json');
   const handoffPacket=JSON.parse(await fs.readFile(await handoffDownload.path(),'utf8'));
   assert.equal(handoffPacket.format,'openworkgraph.evidence-handoff-review.v1');
   assert.equal(handoffPacket.scope,'human_review_only');
   assert.equal(handoffPacket.execution_authorized,false);
   assert.equal(handoffPacket.source_read_authorized,false);
   assert.equal(handoffPacket.idea.idea_id,linked.idea_id);
   assert.equal(handoffPacket.idea.revision,linkedBeforeExport.revision);
   assert.equal(handoffPacket.process.content_sha256,saved.content_sha256);
   assert.equal(handoffPacket.project.project_id,manifest.project_id);
   assert.equal(handoffPacket.project.spec_sha256,manifest.spec_sha256);
   // The lineage manifest lives inside the ZIP, so it cannot carry the ZIP's own hash;
   // compare with the hash of the downloaded archive instead.
   assert.equal(handoffPacket.project.archive_sha256,projectResponse.headers()['x-owg-archive-sha256']);
   assert(handoffPacket.readiness.blockers.includes('dataset_origin_not_linked'));
   assert(handoffPacket.readiness.blockers.includes('no_imported_report'));
   assert(handoffPacket.readiness.blockers.includes('execution_and_business_outcomes_unverified'));
   assert.equal(handoffPacket.readiness.verified_business_outcomes,false);
   // Fresh handoff is a real authenticated GET, and a changed review basis
   // must refuse export instead of silently handing off stale state.
   const journeyRoute='**/v1/automation-pipeline/'+linked.idea_id+'/journey';
   let handoffReads=0,refusedDownloads=0;
   const countRefused=()=>{refusedDownloads++;};
   page.on('download',countRefused);
   await page.route(journeyRoute,async route=>{
     handoffReads++;
     const response=await route.fetch();
     const changed=await response.json();
     changed.idea={...changed.idea,revision:changed.idea.revision+1};
     await route.fulfill({response,json:changed});
   });
   await page.locator('#owgPipelineJourneyReviewPacket').click();
   await page.locator('#owgPipelineJourneyGuideStatus').filter({hasText:'Packet withheld'}).waitFor();
   assert.equal(handoffReads,1);
   assert.equal(refusedDownloads,0,'changed review basis must not trigger a download');
   await page.unroute(journeyRoute);
   page.off('download',countRefused);
   // The first project view (without importing a packet) must offer actual
   // blocker-specific human review routes, never claim to resolve a blocker.
   const blockers=page.locator('#owgPipelineJourneyReadiness');
   assert.match(await blockers.textContent(),/Return to the originating event-log workspace/);
   assert.equal(await blockers.locator('#owgPipelineBlocker_no_imported_report').count(),1);
   await blockers.locator('#owgPipelineBlocker_no_imported_report').focus();
   await page.keyboard.press('Enter');
   await page.locator('#owgPipelineReportProject').waitFor();
   assert.equal(await page.locator('#owgPipelineReportProject').inputValue(),manifest.project_id);
   await blockers.locator('#owgPipelineBlocker_execution_and_business_outcomes_unverified').click();
   await page.locator('#owgPipelineSourceProject').waitFor();
   assert.equal(await page.locator('#owgPipelineSourceProject').inputValue(),manifest.project_id);
   assert.equal(await page.locator('#owgPipelineSourceConsent').isChecked(),false);
   assert.match(await blockers.locator('#owgPipelineJourneyBlockerStatus').textContent(),/blocker remains outstanding/);
   assert.match(await blockers.textContent(),/Execution, causality and business outcomes not independently verified/);
   assert.equal(guidedWrites,writesBeforePacket,'first-view blocker routes are navigation only');
   assert.equal(guidedWrites,writesBeforePacket,'review packet must not write or read a provider');
   assert(!JSON.stringify(handoffPacket).includes('PRIVATE_RAW_CASE_VALUE'));
   assert(!JSON.stringify(handoffPacket).includes('owg:r:'));
   // Importing a local review packet performs a fresh session-authenticated
   // journey read and compares identities; it never restores approval.
   const priorPacket=page.locator('#owgPipelineJourneyPriorPacket');
   const setPacket=async packet=>priorPacket.setInputFiles({
     name:'prior-handoff-review.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(packet))
   });
   await setPacket(handoffPacket);
   const [comparisonResponse]=await Promise.all([
     page.waitForResponse(r=>r.url().endsWith('/'+linked.idea_id+'/journey')&&r.request().method()==='GET'),
     page.locator('#owgPipelineJourneyComparePacket').click()
   ]);
   assert.equal(comparisonResponse.status(),200);
   await page.locator('#owgPipelineJourneyCompareResult').getByText(/Recorded fields match the current local references/).waitFor();
   assert.equal(guidedWrites,writesBeforePacket,'local packet comparison must not write');
   const matchingInspection=page.locator('#owgPipelineJourneyInspectionWorklist');
   assert(await matchingInspection.locator('input[type=checkbox]').count()>0,
     'even a matching snapshot still has outstanding human checks');
   assert((await matchingInspection.textContent()).includes('All approval and verification gates remain open.'));

   const alteredPacket=JSON.parse(JSON.stringify(handoffPacket));
   alteredPacket.process.status='changed';
   alteredPacket.project.spec_sha256='a'.repeat(64);
   alteredPacket.source_check_exports.count+=1;
   alteredPacket.readiness.blockers.push('idea_not_approved');
   await setPacket(alteredPacket);
   await page.locator('#owgPipelineJourneyComparePacket').click();
   await page.locator('#owgPipelineJourneyCompareResult').getByText(/Recorded fields changed since the saved packet/).waitFor();
   const comparisonText=await page.locator('#owgPipelineJourneyCompareResult').textContent();
   assert(comparisonText.includes('Saved process availability'));
   assert(comparisonText.includes('Project revision and artifact hashes'));
   // Human-inspection checklist is local and never approves any of the
   // underlying decision/source/execution gates. Export is pinned to both
   // snapshots and contains no raw case, receipt or free-form user text.
   const inspectionWorklist=page.locator('#owgPipelineJourneyInspectionWorklist');
   const inspectionChecks=inspectionWorklist.locator('input[type=checkbox]');
   assert(await inspectionChecks.count()>=5);
   await inspectionChecks.first().focus();
   await page.keyboard.press('Space');
   assert(await inspectionChecks.first().isChecked(),'keyboard can mark inspected locally');
   const [inspectionDownload]=await Promise.all([
     page.waitForEvent('download'),
     inspectionWorklist.locator('#owgPipelineJourneyInspectionDownload').click()
   ]);
   assert.equal(inspectionDownload.suggestedFilename(),'owg-human-inspection-worklist.json');
   const inspectionRecord=JSON.parse(await fs.readFile(await inspectionDownload.path(),'utf8'));
   assert.equal(inspectionRecord.format,'openworkgraph.handoff-human-inspection.v1');
   assert.equal(inspectionRecord.scope,'local_human_inspection_only');
   assert.equal(inspectionRecord.idea_id,linked.idea_id);
   assert.equal(inspectionRecord.project_id,manifest.project_id);
   assert.equal(inspectionRecord.saved_basis.project_spec_sha256,'a'.repeat(64));
   assert.equal(inspectionRecord.current_basis.project_spec_sha256,manifest.spec_sha256);
   assert.equal(inspectionRecord.current_basis.process_sha256,saved.content_sha256);
   assert.equal(inspectionRecord.inspected_count,1);
   assert(inspectionRecord.pending_inspection_count>0);
   assert(inspectionRecord.items.some(item=>item.kind==='changed_area'&&item.inspected_locally));
   assert(inspectionRecord.items.some(item=>item.kind==='outstanding_blocker'&&!item.inspected_locally));
   for(const flag of ['execution_authorized','source_read_authorized','human_approval_granted',
     'verified_execution','verified_business_outcomes'])assert.equal(inspectionRecord[flag],false);
   assert.equal(inspectionRecord.source_and_outcome_verification,'not_established');
   assert(!JSON.stringify(inspectionRecord).includes('PRIVATE_RAW_CASE_VALUE'));
   assert(!JSON.stringify(inspectionRecord).includes('owg:r:'));
   assert(!JSON.stringify(inspectionRecord).includes('raw_receipt'));
   assert.match(inspectionRecord.comparison_sha256,/^[a-f0-9]{64}$/);
   // One portable file carries the saved packet and the exact comparison-bound
   // inspection notes. The browser must re-fetch the current journey on import.
   const [bundleDownload]=await Promise.all([
     page.waitForEvent('download'),
     inspectionWorklist.locator('#owgPipelineJourneyBundleDownload').click()
   ]);
   assert.equal(bundleDownload.suggestedFilename(),'owg-resumable-human-review.json');
   const reviewBundle=JSON.parse(await fs.readFile(await bundleDownload.path(),'utf8'));
   assert.equal(reviewBundle.format,'openworkgraph.handoff-human-review-bundle.v1');
   assert.equal(reviewBundle.scope,'local_human_review_only');
   assert.equal(reviewBundle.execution_authorized,false);
   assert.equal(reviewBundle.source_read_authorized,false);
   assert.deepEqual(reviewBundle.saved_packet,alteredPacket);
   assert.equal(reviewBundle.inspection_worklist.inspected_count,1);
   assert.equal(reviewBundle.inspection_worklist.comparison_sha256,inspectionRecord.comparison_sha256);
   assert(!JSON.stringify(reviewBundle).includes('PRIVATE_RAW_CASE_VALUE'));
   assert(!JSON.stringify(reviewBundle).includes('raw_receipt'));
   // The first-class entry point must resume without manually locating the
   // idea, choosing a project or opening the previous review panel.
   const directResume=await context.newPage();
   let directResumeWrites=0;
   directResume.on('request',request=>{
     if(request.url().startsWith(base+'/v1/')&&!['GET','HEAD','OPTIONS'].includes(request.method()))
       directResumeWrites++;
   });
   await directResume.goto(base+'/#session='+session);
   await directResume.locator('[role=tab][data-tab=evidence]').click();
   await directResume.locator('#owgPipelineResumeBundleFile').setInputFiles({
     name:'resume-from-home.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(reviewBundle))
   });
   assert.equal(await directResume.locator('#owgPipelineJourneyProject').count(),0,
     'no idea or project was manually opened');
   await directResume.locator('#owgPipelineResumeBundle').focus();
   await directResume.keyboard.press('Enter');
   await directResume.locator('#owgPipelineResumeStatus')
     .filter({hasText:/Fresh comparison completed/}).waitFor();
   assert.equal(await directResume.locator('#owgPipelineJourneyProject').inputValue(),manifest.project_id);
   await directResume.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/Resumed 1 local inspection marks from one review bundle/}).waitFor();
   assert(await directResume.locator('#owgPipelineJourneyInspectionWorklist input[type=checkbox]').first().isChecked());
   assert.equal(await directResume.locator('#owgPipelineSourceConsent').count(),0,
     'resume does not even open the consent-gated source-check form');
   assert.equal(directResumeWrites,0,'direct resume uses only authenticated local GETs');
   // A valid-looking but unavailable project must never silently switch to
   // another project or replay inspection marks.
   const missingProjectBundle=JSON.parse(JSON.stringify(reviewBundle));
   missingProjectBundle.saved_packet.project.project_id='deleted-project-id';
   missingProjectBundle.inspection_worklist.project_id='deleted-project-id';
   await directResume.locator('#owgPipelineResumeBundleFile').setInputFiles({
     name:'deleted-project.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(missingProjectBundle))
   });
   await directResume.locator('#owgPipelineResumeBundle').click();
   await directResume.locator('#owgPipelineResumeStatus')
     .filter({hasText:/Exact saved project is unavailable or deleted/}).waitFor();
   assert.equal(await directResume.locator('#owgPipelineJourneyProject').count(),0,
     'unavailable project refuses fallback selection');
   for(const bad of [
     {...reviewBundle,execution_authorized:true},
     {...reviewBundle,extra_approval:true},
     {...reviewBundle,inspection_worklist:{...reviewBundle.inspection_worklist,human_approval_granted:true}}
   ]){
     await directResume.locator('#owgPipelineResumeBundleFile').setInputFiles({
       name:'forged-review.json',mimeType:'application/json',
       buffer:Buffer.from(JSON.stringify(bad))
     });
     await directResume.locator('#owgPipelineResumeBundle').click();
     await directResume.locator('#owgPipelineResumeStatus')
       .filter({hasText:/Could not resume review/}).waitFor();
   }
   await directResume.locator('#owgPipelineResumeBundleFile').setInputFiles({
     name:'oversized-review.json',mimeType:'application/json',buffer:Buffer.alloc(65537,65)
   });
   await directResume.locator('#owgPipelineResumeBundle').click();
   await directResume.locator('#owgPipelineResumeStatus')
     .filter({hasText:/no larger than 64 KiB/}).waitFor();
   assert.equal(directResumeWrites,0,'invalid, oversized and missing-project resumes never write');
   // Changing the selected file while the authenticated journey is in flight
   // must invalidate that response rather than restoring old marks.
   let releaseDirectJourney,journeyWasHeld;
   const directJourneyHeld=new Promise(resolve=>{releaseDirectJourney=resolve;});
   const directJourneyReached=new Promise(resolve=>{journeyWasHeld=resolve;});
   await directResume.route('**/v1/automation-pipeline/'+linked.idea_id+'/journey',async route=>{
     journeyWasHeld();await directJourneyHeld;await route.continue();
   });
   await directResume.locator('#owgPipelineResumeBundleFile').setInputFiles({
     name:'race-original.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(reviewBundle))
   });
   await directResume.locator('#owgPipelineResumeBundle').click();
   await directJourneyReached;
   await directResume.locator('#owgPipelineResumeBundleFile').setInputFiles({
     name:'race-changed.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(reviewBundle))
   });
   releaseDirectJourney();
   await directResume.locator('#owgPipelineResumeStatus')
     .filter({hasText:/File selected. Resume explicitly/}).waitFor();
   assert.equal(await directResume.locator('#owgPipelineJourneyProject').count(),0,
     'stale journey response cannot select a project after the file changes');
   assert.equal(directResumeWrites,0,'stale resume never writes');
   await directResume.close();
   // A local file can resume only the same explicit human inspection after
   // reopening the dashboard. This never changes server-side approval state.
   await inspectionChecks.first().uncheck();
   const inspectionFilePayload={
     name:'previous-inspection.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(inspectionRecord))
   };
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionImportFile').setInputFiles(inspectionFilePayload);
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestore').click();
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/Restored 1 local inspection marks/}).waitFor();
   assert(await inspectionChecks.first().isChecked(),'same-comparison import restores a local mark');
   await inspectionChecks.first().uncheck();
   const wrongInspection={...inspectionRecord,project_id:'unrelated-project'};
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionImportFile').setInputFiles({
     name:'wrong-inspection.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(wrongInspection))
   });
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestore').click();
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/does not match this exact fresh comparison/}).waitFor();
   assert(!await inspectionChecks.first().isChecked(),'wrong-project worklist must not restore marks');
   const legacyInspection={...inspectionRecord};
   delete legacyInspection.comparison_sha256;
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionImportFile').setInputFiles({
     name:'legacy-inspection.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(legacyInspection))
   });
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestore').click();
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/does not match this exact fresh comparison/}).waitFor();
   assert(!await inspectionChecks.first().isChecked(),'old unbound worklists must not restore marks');
   const forgedInspection={...inspectionRecord,execution_authorized:true};
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionImportFile').setInputFiles({
     name:'forged-inspection.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(forgedInspection))
   });
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestore').click();
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/does not match this exact fresh comparison/}).waitFor();
   assert(!await inspectionChecks.first().isChecked(),'imported execution claims are rejected');
   const staleInspection={...inspectionRecord,comparison_sha256:'f'.repeat(64)};
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionImportFile').setInputFiles({
     name:'stale-inspection.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(staleInspection))
   });
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestore').click();
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/does not match this exact fresh comparison/}).waitFor();
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionImportFile').setInputFiles({
     name:'oversized-inspection.json',mimeType:'application/json',
     buffer:Buffer.alloc(65537,0x20)
   });
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestore').click();
   await inspectionWorklist.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/no larger than 64 KiB/}).waitFor();
   assert.equal(guidedWrites,writesBeforePacket,'worklist reimport must remain read-only');

   const inspectionRestart=await context.newPage();
   let inspectionRestartWrites=0;
   inspectionRestart.on('request',r=>{
     if(r.url().startsWith(base+'/v1/')&&!['GET','HEAD','OPTIONS'].includes(r.method()))
       inspectionRestartWrites++;
   });
   await inspectionRestart.goto(base+'/#session='+session);
   await inspectionRestart.locator('[role=tab][data-tab=evidence]').click();
   await inspectionRestart.locator('#owgPipelineCard').waitFor();
   await inspectionRestart.evaluate(id=>window.dispatchEvent(new CustomEvent(
     'owg-pipeline-open',{detail:{idea_id:id}})),linked.idea_id);
   await inspectionRestart.locator('#owgPipelineProcessStatus').filter({hasText:'Current saved revision'}).waitFor();
   await inspectionRestart.locator('#owgPipelineJourney').click();
   await inspectionRestart.locator('#owgPipelineJourneyGuide').waitFor();
   await inspectionRestart.locator('#owgPipelineJourneyProject').selectOption(manifest.project_id);
   await inspectionRestart.locator('#owgPipelineJourneyPriorPacket').setInputFiles({
     name:'original-review.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(alteredPacket))
   });
   await inspectionRestart.locator('#owgPipelineJourneyComparePacket').click();
   await inspectionRestart.locator('#owgPipelineJourneyInspectionWorklist').waitFor();
   const restartedChecks=inspectionRestart.locator('#owgPipelineJourneyInspectionWorklist input[type=checkbox]');
   assert(!await restartedChecks.first().isChecked(),'restart never silently restores inspection marks');
   await inspectionRestart.locator('#owgPipelineJourneyInspectionImportFile').setInputFiles(inspectionFilePayload);
   await inspectionRestart.locator('#owgPipelineJourneyInspectionRestore').focus();
   await inspectionRestart.keyboard.press('Enter');
   await inspectionRestart.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/Restored 1 local inspection marks/}).waitFor();
   assert(await restartedChecks.first().isChecked(),'explicit keyboard import resumes the exact inspection after restart');
   // Repeating with a single bundle needs only one file selection and one
   // explicit compare action, not a second worklist selection.
   await inspectionRestart.locator('#owgPipelineJourneyPriorPacket').setInputFiles({
     name:'resumable-review.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(reviewBundle))
   });
   await inspectionRestart.locator('#owgPipelineJourneyComparePacket').focus();
   await inspectionRestart.keyboard.press('Enter');
   await inspectionRestart.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/Resumed 1 local inspection marks from one review bundle/}).waitFor();
   assert(await inspectionRestart.locator('#owgPipelineJourneyInspectionWorklist input[type=checkbox]').first().isChecked());
   // Wrapper-level forged authorization and unrelated project are refused.
   for(const forgedBundle of [
     {...reviewBundle,execution_authorized:true},
     {...reviewBundle,saved_packet:{...reviewBundle.saved_packet,project:{
       ...reviewBundle.saved_packet.project,project_id:'wrong-project'}}},
     {...reviewBundle,source_read_authorized:true},
     {...reviewBundle,extra_approval:true}
   ]){
     await inspectionRestart.locator('#owgPipelineJourneyPriorPacket').setInputFiles({
       name:'invalid-review-bundle.json',mimeType:'application/json',
       buffer:Buffer.from(JSON.stringify(forgedBundle))
     });
     await inspectionRestart.locator('#owgPipelineJourneyComparePacket').click();
     await inspectionRestart.locator('#owgPipelineJourneyCompareResult')
       .filter({hasText:/Invalid human review bundle|belongs to another idea or project/}).waitFor();
     assert.equal(await inspectionRestart.locator('#owgPipelineJourneyInspectionWorklist').count(),0);
   }
   assert.equal(inspectionRestartWrites,0,'review restoration never writes server state');
   await inspectionRestart.close();
   const invalidInspection=await page.evaluate(([oldPacket,newPacket])=>{
     try{
       window.__owgPipelineModel.handoffInspectionWorklist(oldPacket,newPacket,
         ['change:invented-unreviewed-category'],'2026-11-02T00:00:00Z');
       return false;
     }catch{return true;}
   },[alteredPacket,handoffPacket]);
   assert.equal(invalidInspection,true,'cannot import arbitrary inspection or approval claims');
   assert.equal(guidedWrites,writesBeforePacket,'inspection and export must not write or read source');
   const driftActions=page.locator('#owgPipelineJourneyDriftActions');
   assert(await driftActions.getByRole('button',{name:'Inspect exact saved process revision'}).isEnabled());
   assert((await driftActions.textContent()).includes('Review changed areas'));
   // Keyboard navigation is an explicit review action, not an automatic export.
   await driftActions.getByRole('button',{name:'Inspect selected immutable project'}).focus();
   await page.keyboard.press('Enter');
   assert.equal(await page.evaluate(()=>document.activeElement.id),'owgPipelineJourneyProject');
   await driftActions.getByRole('button',{name:'Prepare separate source review for this project'}).click();
   await page.locator('#owgPipelineSourceProject').waitFor();
   assert.equal(await page.locator('#owgPipelineSourceProject').inputValue(),manifest.project_id);
   assert.equal(await page.locator('#owgPipelineSourceConsent').isChecked(),false);
   await driftActions.getByRole('button',{name:'Inspect outstanding human review checks'}).click();
   assert.equal(await page.evaluate(()=>document.activeElement.id),'owgPipelineJourneyReadiness');
   assert.equal(guidedWrites,writesBeforePacket,'drift review navigation must not write or read source');
   const wrongPacket=JSON.parse(JSON.stringify(handoffPacket));
   wrongPacket.project.project_id='unrelated-project';
   await setPacket(wrongPacket);
   assert.equal(await page.locator('#owgPipelineJourneyInspectionWorklist').count(),0,
     'new packet selection must invalidate old local inspection marks and download');
   await page.locator('#owgPipelineJourneyComparePacket').click();
   await page.locator('#owgPipelineJourneyCompareResult').filter({hasText:/belongs to another idea or project/}).waitFor();
   assert.equal(await page.locator('#owgPipelineJourneyDriftActions').count(),0,'invalid packet must clear actionable review links');
   await priorPacket.setInputFiles({name:'huge.json',mimeType:'application/json',buffer:Buffer.alloc(65537,32)});
   await page.locator('#owgPipelineJourneyComparePacket').click();
   await page.locator('#owgPipelineJourneyCompareResult').filter({hasText:/no larger than 64 KiB/}).waitFor();
   await setPacket(handoffPacket);
   assert.equal(guidedWrites,writesBeforePacket,'invalid packets must not write or upload');
   // A different selected project must not inherit the first project's hashes.
   const secondPacket=await page.evaluate((packet)=>{
     const model=window.__owgPipelineModel;
     const journey={idea:{revision:packet.idea.revision,state:'approved'},process_status:{status:'current',process_reference:packet.process},
       projects:[{...packet.project,project_id:'second-project',spec_sha256:'b'.repeat(64),archive_sha256:'c'.repeat(64),
         reported_specifications:[],source_check_exports:{count:0}}]};
     return model.handoffReviewPacket(journey,'second-project',packet.idea.idea_id,'2026-11-02T00:00:00Z');
   },handoffPacket);
   assert.equal(secondPacket.project.project_id,'second-project');
   assert.equal(secondPacket.project.spec_sha256,'b'.repeat(64));
   assert.notEqual(secondPacket.project.spec_sha256,handoffPacket.project.spec_sha256);
   const boundedPacket=await page.evaluate((packet)=>{
     const journey={idea:{revision:packet.idea.revision,state:'approved'},
       process_status:{status:'current',process_reference:packet.process},
       dataset_origins:Array.from({length:65},()=>({status:'current',raw_case_text:'SECRET'})),
       projects:[{...packet.project,project_id:'bounded',reported_specifications:Array.from({length:65},()=>({status:'matching_reported_specification',raw_receipt:'SECRET'})),
         source_check_exports:{count:0}}]};
     return window.__owgPipelineModel.handoffReviewPacket(journey,'bounded',packet.idea.idea_id,'2026-11-02T00:00:00Z');
   },handoffPacket);
   assert.equal(boundedPacket.dataset_origins.length,64);
   assert.equal(boundedPacket.reported_specifications.length,64);
   assert.equal(boundedPacket.dataset_origins_truncated,true);
   assert.equal(boundedPacket.reported_specifications_truncated,true);
   assert(boundedPacket.readiness.blockers.includes('dataset_origin_list_truncated'));
   assert(boundedPacket.readiness.blockers.includes('reported_specification_list_truncated'));
   assert(!JSON.stringify(boundedPacket).includes('SECRET'));
   const writesBeforeNavigation=guidedWrites;
   await page.locator('#owgPipelineJourneyReports').click();
   await page.locator('#owgPipelineReportProject').waitFor();
   assert.equal(await page.locator('#owgPipelineReportProject').inputValue(),manifest.project_id);
   await page.locator('#owgPipelineJourneySource').click();
   await page.locator('#owgPipelineSourceProject').waitFor();
   assert.equal(await page.locator('#owgPipelineSourceProject').inputValue(),manifest.project_id);
   assert.equal(await page.locator('#owgPipelineSourceConsent').isChecked(),false);
   assert.equal(guidedWrites,writesBeforeNavigation,'stage navigation is read-only');
   // Source-state checks are explicitly confirmed and downloaded only. The
   // unobserved synthetic record must remain unknown and never reach a provider.
   let sourceDownloads=0;page.on('download',d=>{if(d.suggestedFilename()==='owg-project-source-check.json')sourceDownloads++;});
   await page.locator('#owgPipelineSourceChecks').click();
   await page.locator('#owgPipelineSourceExpectation option').waitFor({state:'attached'});
   assert(await page.locator('#owgPipelineSourceExport').isDisabled());
   // Every options reload or re-render clears the record and consent on purpose. On a slow
   // runner that can land after the form was filled, so fill again until a valid record plus
   // consent enables the export; the export must never enable without both.
   const sourceA='owg:r:'+'a'.repeat(32),sourceB='owg:r:'+'b'.repeat(32),sourceC='owg:r:'+'c'.repeat(32);
   let sourceReady=false;
   for(let attempt=0;attempt<5&&!sourceReady;attempt++){
     await page.waitForFunction(()=>{const c=document.querySelector('#owgPipelineSourceConsent');return c&&!c.disabled;});
     await page.locator('#owgPipelineSourceRecord').fill(sourceA);
     assert(await page.locator('#owgPipelineSourceExport').isDisabled(),'a record without consent cannot export');
     await page.locator('#owgPipelineSourceConsent').check();
     sourceReady=await page.waitForFunction(()=>!document.querySelector('#owgPipelineSourceExport').disabled,null,{timeout:3000})
       .then(()=>true,()=>false);
   }
   assert(sourceReady,'a valid record and explicit consent enable the source-check export: '+JSON.stringify(await page.evaluate(()=>{
     const q=id=>document.querySelector('#'+id);
     return {consent:q('owgPipelineSourceConsent')?.checked,consentDisabled:q('owgPipelineSourceConsent')?.disabled,
       exportDisabled:q('owgPipelineSourceExport')?.disabled,record:q('owgPipelineSourceRecord')?.value,
       options:q('owgPipelineSourceExpectation')?.options.length};})));
   await page.locator('#owgPipelineSourceRecord').fill(sourceB);
   assert.equal(await page.locator('#owgPipelineSourceConsent').isChecked(),false);
   assert(await page.locator('#owgPipelineSourceExport').isDisabled());
   await page.locator('#owgPipelineSourceConsent').check();
   const [checkDownload,checkResponse]=await Promise.all([page.waitForEvent('download'),
     page.waitForResponse(r=>r.url().endsWith('/source-check-export')&&r.request().method()==='POST'),
     page.locator('#owgPipelineSourceExport').click()]);
   assert.equal(checkResponse.status(),200);
   const checkBytes=await fs.readFile(await checkDownload.path());const checkDoc=JSON.parse(checkBytes.toString('utf8'));
   assert.equal(createHash('sha256').update(checkBytes).digest('hex'),checkResponse.headers()['x-owg-document-sha256']);
   assert.equal(checkDoc.project_id,manifest.project_id);assert.equal(checkDoc.spec_sha256,manifest.spec_sha256);
   assert.equal(checkDoc.receipt.resource_ref,sourceB);assert.equal(checkDoc.receipt.availability,'unknown');
   assert.equal(checkDoc.receipt.operation_verified,false);assert.equal(checkDoc.receipt_body_persisted,false);
   assert.equal(checkDoc.agent_caused_operation_verified,false);assert.equal(checkDoc.reported_run_case_identity_verified,false);
   await page.locator('#owgPipelineSourceCheckForm').getByRole('status').filter({hasText:'Source-check document downloaded.'}).waitFor();
   assert.equal(await page.locator('#owgPipelineSourceRecord').inputValue(),'');
   assert.equal(await page.locator('#owgPipelineSourceConsent').isChecked(),false);
   const checkHistory=await page.evaluate(async({id,project})=>(await fetch('/v1/automation-pipeline/'+id+'/projects/'+project+'/source-check-exports')).json(),{id:linked.idea_id,project:manifest.project_id});
   assert.equal(checkHistory.exports.length,1);assert.equal(checkHistory.exports[0].document_sha256,checkResponse.headers()['x-owg-document-sha256']);
   assert(!JSON.stringify(checkHistory).includes(sourceB));assert(!JSON.stringify(checkHistory).includes('resource_ref'));
   const reviewFile=page.locator('#owgPipelineSourceReviewFile');
   await reviewFile.setInputFiles({name:'original.json',mimeType:'application/json',buffer:checkBytes});
   await page.getByRole('button',{name:'Reconcile original downloaded check',exact:true}).click();
   await page.getByText('Exact retained export bytes match',{exact:false}).waitFor();
   await page.getByText('Historical source operation: not established',{exact:false}).waitFor();
   await reviewFile.setInputFiles({name:'changed.json',mimeType:'application/json',buffer:Buffer.concat([checkBytes,Buffer.from(' ')])});
   await page.getByRole('button',{name:'Reconcile original downloaded check',exact:true}).click();
   await page.getByText('document does not match a retained export for this project',{exact:false}).waitFor();
   assert.equal(sourceDownloads,1);
   // Reconcile a complete declared cohort using the actual unknown receipt and a missing case.
   const cohortPanel=page.locator('#owgProjectSourceCohort');
   await cohortPanel.locator(':scope > summary').click();
   await cohortPanel.getByRole('button',{name:'Load confirmed project expectations',exact:true}).click();
   await cohortPanel.getByLabel('Declared case ID',{exact:true}).fill('case_1');
   await cohortPanel.getByLabel('Case observed record reference',{exact:true}).fill(sourceB);
   await cohortPanel.getByLabel('Original case source-check document (optional)',{exact:true}).setInputFiles({name:'original.json',mimeType:'application/json',buffer:checkBytes});
   await cohortPanel.getByRole('button',{name:'Add declared source-check case',exact:true}).click();
   await cohortPanel.getByText('case_1 ·', {exact:false}).first().waitFor();
   await cohortPanel.getByLabel('Declared case ID',{exact:true}).fill('case_2');
   await cohortPanel.getByRole('button',{name:'Add declared source-check case',exact:true}).click();
   await cohortPanel.getByRole('button',{name:'Reconcile declared cohort',exact:true}).click();
   await cohortPanel.getByText('2 declared cases · 0 historical operations reported verified · 1 not established · 1 missing documents',{exact:true}).waitFor();
   const [cohortDownload]=await Promise.all([page.waitForEvent('download'),cohortPanel.getByRole('button',{name:'Download cohort review JSON',exact:true}).click()]);
   const cohortReport=JSON.parse(await fs.readFile(await cohortDownload.path(),'utf8'));
   assert.equal(cohortReport.business_outcomes_verified,false);assert.equal(cohortReport.case_association_verified,false);
   assert.equal(cohortReport.cases[0].document_sha256,checkHistory.exports[0].document_sha256);
   assert(!JSON.stringify(cohortReport).includes(sourceB));
   await cohortPanel.getByRole('button',{name:'Remove case_2',exact:true}).click();
   assert(await cohortPanel.getByRole('button',{name:'Download cohort review JSON',exact:true}).isDisabled());
   await cohortPanel.locator(':scope > summary').click();
   const sourceAudit=await page.evaluate(async()=>window.axe.run(document.querySelector('#owgPipelineCard'),{
     runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},resultTypes:['violations']}));
   assert.deepEqual(sourceAudit.violations.map(v=>v.id),[]);
   // Changing the selected record while a source response is held must prevent
   // a late download from appearing to describe the new record.
   let heldRoute,signalHeld;const held=new Promise(resolve=>{signalHeld=resolve;});
   await page.route('**/source-check-export',route=>{heldRoute=route;signalHeld();});
   await page.locator('#owgPipelineSourceRecord').fill(sourceB);await page.locator('#owgPipelineSourceConsent').check();
   await page.locator('#owgPipelineSourceExport').click();await held;
   await page.locator('#owgPipelineSourceRecord').fill(sourceC);await heldRoute.continue();
   await page.waitForFunction(()=>!document.getElementById('owgPipelineSourceConsent').disabled);
   assert.equal(sourceDownloads,1);assert.equal(await page.locator('#owgPipelineSourceRecord').inputValue(),sourceC);
   assert.equal(await page.locator('#owgPipelineSourceConsent').isChecked(),false);
   await page.unroute('**/source-check-export');
   const reported=await page.evaluate(async specHash=>{
     const doc={format:'openworkgraph.automation-run-report.v1',deployment:{name:'Synthetic renewal report',runtime:'openai-agents',workflow_spec_sha256:specHash},
       runs:[{run_id:'reported_run',started_at:'2024-03-01T10:00:00Z',finished_at:'2024-03-01T10:01:00Z',status:'succeeded',steps:[],
         outcome:{verified:true,source:'CLIENT_ASSERTION_NOT_INDEPENDENT'}}]};
     const r=await fetch('/v1/automation-monitoring/reports',{method:'POST',headers:{'Content-Type':'application/json','X-OWG-Local-Storage-Confirmed':'true'},body:JSON.stringify(doc)});
     if(!r.ok)throw new Error(await r.text());return r.json();
   },manifest.spec_sha256);
   await page.locator('#owgPipelineReviewReports').click();
   await page.locator('#owgPipelineReportDeployment').selectOption(reported.deployment.deployment_id);
   await page.locator('#owgPipelineLinkReport').click();
   await page.locator('#owgPipelineReportLinks').getByRole('status').filter({hasText:'monitoring specification changed'}).waitFor();
   // A report's declared hash alone is insufficient. Attach the actual exported spec.
   await page.evaluate(async({id,spec})=>{
     const r=await fetch('/v1/automation-monitoring/deployments/'+id+'/design',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)});
     if(!r.ok)throw new Error(await r.text());
   },{id:reported.deployment.deployment_id,spec:exportedSpec});
   await page.locator('#owgPipelineReviewReports').click();
   await page.locator('#owgPipelineLinkReport').click();
   await page.locator('#owgPipelineReportLinks li').filter({hasText:'Matching reported specification'}).waitFor();
   const linkedReports=await page.evaluate(async id=>(await fetch('/v1/automation-pipeline/'+id+'/project-reports')).json(),linked.idea_id);
   assert.equal(linkedReports.links.length,1);assert.equal(linkedReports.business_outcomes_verified,false);
   // Reopen the pinned journey after a dashboard restart in another tab.
   const resumed=await context.newPage();
   await resumed.goto(base+'/#session='+session);
   await resumed.locator('[role=tab][data-tab=evidence]').click();
   await resumed.locator('#owgPipelineCard').waitFor();
   await resumed.evaluate(id=>window.dispatchEvent(new CustomEvent('owg-pipeline-open',{detail:{idea_id:id}})),linked.idea_id);
   await resumed.locator('#owgPipelineProcessStatus').filter({hasText:'Current saved revision'}).waitFor();
   await resumed.locator('#owgPipelineJourney').click();
   await resumed.locator('#owgPipelineJourneyGuide').waitFor();
   assert.match(await resumed.locator('#owgPipelineJourneyStages').textContent(),/✓ Runs reported for a matching specification — 1 reported run\(s\)/);
   assert.equal(await resumed.locator('#owgPipelineJourneyImportRuns').count(),0,'no run-import prompt once a run is reported');
   await resumed.locator('#owgPipelineJourneyProject').selectOption(manifest.project_id);
   await resumed.locator('#owgPipelineJourneyArtifact').getByText(/Matching reported specification/).waitFor();
   const [resumedDownload]=await Promise.all([resumed.waitForEvent('download'),
     resumed.locator('#owgPipelineJourneyReviewPacket').click()]);
   const resumedPacket=JSON.parse(await fs.readFile(await resumedDownload.path(),'utf8'));
   assert.equal(resumedPacket.project.project_id,manifest.project_id);
   assert.equal(resumedPacket.project.spec_sha256,manifest.spec_sha256);
   assert.equal(resumedPacket.reported_specifications[0].status,'matching_reported_specification');
   assert(!resumedPacket.readiness.blockers.includes('no_imported_report'));
   assert(resumedPacket.readiness.blockers.includes('execution_and_business_outcomes_unverified'));
   // A previously saved pre-report packet now reveals a real report-status drift.
   await resumed.locator('#owgPipelineJourneyPriorPacket').setInputFiles({
     name:'before-report.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(handoffPacket))
   });
   await resumed.locator('#owgPipelineJourneyComparePacket').click();
   await resumed.locator('#owgPipelineJourneyCompareResult').getByText(/Recorded fields changed since the saved packet/).waitFor();
   // The report was imported after the original inspection. A single-file
   // review bundle still shows drift, but cannot restore old inspection marks.
   await resumed.locator('#owgPipelineJourneyPriorPacket').setInputFiles({
     name:'stale-review-bundle.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(reviewBundle))
   });
   await resumed.locator('#owgPipelineJourneyComparePacket').click();
   await resumed.locator('#owgPipelineJourneyCompareResult')
     .getByText(/Recorded fields changed since the saved packet/).waitFor();
   await resumed.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/Bundle inspection marks not restored/}).waitFor();
   assert(!await resumed.locator('#owgPipelineJourneyInspectionWorklist input[type=checkbox]').first().isChecked());
   // The report was imported after the original inspection. A previously
   // exported inspection record must not be replayed on this changed basis.
   await resumed.locator('#owgPipelineJourneyInspectionImportFile').setInputFiles({
     name:'pre-report-inspection.json',mimeType:'application/json',
     buffer:Buffer.from(JSON.stringify(inspectionRecord))
   });
   await resumed.locator('#owgPipelineJourneyInspectionRestore').click();
   await resumed.locator('#owgPipelineJourneyInspectionRestoreStatus')
     .filter({hasText:/does not match this exact fresh comparison/}).waitFor();
   assert(!await resumed.locator('#owgPipelineJourneyInspectionWorklist input[type=checkbox]').first().isChecked(),
     'source/report drift cannot replay old inspection marks');
   const resumedDrift=resumed.locator('#owgPipelineJourneyDriftActions');
   await resumedDrift.getByRole('button',{name:'Review imported reports for this project'}).click();
   await resumed.locator('#owgPipelineReportProject').waitFor();
   assert.equal(await resumed.locator('#owgPipelineReportProject').inputValue(),manifest.project_id);
   await resumedDrift.getByRole('button',{name:'Prepare separate source review for this project'}).click();
   await resumed.locator('#owgPipelineSourceProject').waitFor();
   assert.equal(await resumed.locator('#owgPipelineSourceProject').inputValue(),manifest.project_id);
   assert.equal(await resumed.locator('#owgPipelineSourceConsent').isChecked(),false);

   assert((await resumed.locator('#owgPipelineJourneyResult').textContent()).includes(manifest.spec_sha256));
   await resumed.close();
   await page.locator('#owgPipelineJourney').click();
   const journey=page.locator('#owgPipelineJourneyResult');
   await journey.getByText('Dataset and cohort → process: origin is not linked.',{exact:true}).waitFor();
   await journey.getByText(projectResponse.headers()['x-owg-archive-sha256'],{exact:true}).waitFor();
   await page.locator('#owgPipelineJourneyArtifact').getByText(/Matching reported specification/).waitFor();
   assert((await journey.textContent()).includes(manifest.spec_sha256));
   assert((await journey.textContent()).includes('Receipt and result are not retained'));
   assert((await journey.textContent()).includes('Artifact execution and individual run/case attribution are unverified'));
   assert.equal(linkedReports.links[0].per_run_attribution_verified,false);
   assert.equal(linkedReports.links[0].independent_execution_verified,false);
   const reportsAudit=await page.evaluate(async()=>window.axe.run(document.querySelector('#owgPipelineCard'),{
     runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},resultTypes:['violations']}));
   assert.deepEqual(reportsAudit.violations.map(v=>v.id),[]);
   // Per-run attribution: the run's own report declared the exact spec, so it can be
   // bound to a source check. That binds a reported run; it verifies nothing about it.
   assert.equal(linkedReports.links[0].runs_reporting_specification_count,1);
   assert.equal(linkedReports.links[0].unhashed_run_count,0);
   await page.locator('#owgPipelineReportLinks li').filter({hasText:'1 runs reported this exact specification, 0 without a hash'}).waitFor();
   await page.locator('#owgPipelineSourceChecks').click();
   await page.waitForFunction(()=>document.querySelectorAll('#owgPipelineSourceRun option').length===2);
   let runReady=false;
   for(let attempt=0;attempt<5&&!runReady;attempt++){
     await page.waitForFunction(()=>{const c=document.querySelector('#owgPipelineSourceConsent');return c&&!c.disabled;});
     await page.locator('#owgPipelineSourceRun').selectOption('0');
     await page.locator('#owgPipelineSourceRecord').fill(sourceA);
     await page.locator('#owgPipelineSourceConsent').check();
     runReady=await page.waitForFunction(()=>!document.querySelector('#owgPipelineSourceExport').disabled&&
       document.querySelector('#owgPipelineSourceRun').value==='0',null,{timeout:3000}).then(()=>true,()=>false);
   }
   assert(runReady,'a selected attributed run, record and consent enable the export');
   const [runDownload]=await Promise.all([page.waitForEvent('download'),page.locator('#owgPipelineSourceExport').click()]);
   const runDoc=JSON.parse(await fs.readFile(await runDownload.path(),'utf8'));
   assert.equal(runDoc.run_reference.run_id,'reported_run');
   assert.equal(runDoc.run_reference.run_reported_spec_sha256,manifest.spec_sha256);
   assert.equal(runDoc.association_basis,'user_selected_project_run_expectation_and_exact_observed_record');
   assert.equal(runDoc.reported_run_case_identity_verified,false);
   assert(!JSON.stringify(runDoc).includes('CLIENT_ASSERTION_NOT_INDEPENDENT'));
   await page.locator('#owgPipelineSourceCheckForm').getByRole('status').filter({hasText:'Source-check document downloaded.'}).waitFor();
   await page.evaluate(async id=>fetch('/v1/automation-monitoring/deployments/'+id+'/delete',{method:'POST'}),reported.deployment.deployment_id);
   await page.locator('#owgPipelineReviewReports').click();
   await page.locator('#owgPipelineReportLinks li').filter({hasText:'Reported deployment unavailable'}).waitFor();
   await page.locator('#owgPipelineJourney').click();
   await page.locator('#owgPipelineJourneyArtifact').getByText(/Reported deployment unavailable/).waitFor();
   await page.getByRole('button',{name:'Remove report link '+reported.deployment.deployment_id,exact:true}).click();
   await page.locator('#owgPipelineReportLinks').getByText('No report links recorded.',{exact:true}).waitFor();
   await page.evaluate(async record=>{
     await fetch('/v1/process-catalog',{method:'POST',headers:{'Content-Type':'application/json'},
       body:JSON.stringify({workflow_id:record.workflow_id,title:record.title,process_model:{...record.process_model,goal:'Changed renewal policy'},expected_revision:1,user_confirmed:true})});
   },saved);
   await page.getByRole('button',{name:'Refresh process status',exact:true}).click();
   await page.locator('#owgPipelineProcessStatus').filter({hasText:'Process changed since this idea was created'}).waitFor();
   await page.locator('#owgPipelineJourney').click();
   await journey.getByText(/Saved process renewal_review · revision 1 · changed since this idea/).waitFor();
   await guide.getByText(/Process basis is changed/).waitFor();
   const [changedDownload]=await Promise.all([page.waitForEvent('download'),
     page.locator('#owgPipelineJourneyReviewPacket').click()]);
   const changedPacket=JSON.parse(await fs.readFile(await changedDownload.path(),'utf8'));
   assert.equal(changedPacket.process.status,'changed');
   assert(changedPacket.readiness.blockers.includes('process_not_current'));
   assert(await page.locator('#owgPipelineBlocker_process_not_current').isEnabled(),
     'changed but retained exact revision can be reviewed');
   await page.locator('#owgPipelineBlocker_process_not_current').focus();
   await page.keyboard.press('Enter');
   await page.locator('#owgCatalogStatus').filter({hasText:'Opened immutable revision 1.'}).waitFor();
   await page.locator('#owgPipelineJourneyPriorPacket').setInputFiles({
     name:'original-review.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(handoffPacket))
   });
   await page.locator('#owgPipelineJourneyComparePacket').click();
   await page.locator('#owgPipelineJourneyCompareResult').getByText(/Recorded fields changed since the saved packet/).waitFor();
   assert((await page.locator('#owgPipelineJourneyCompareResult').textContent()).includes('Saved process availability'));
   assert(await page.locator('#owgPipelineJourneyDriftActions').getByRole('button',{name:'Inspect exact saved process revision'}).isEnabled());

   assert(await guide.locator('#owgPipelineJourneyOpenProcess').isEnabled());
   page.once('dialog',dialog=>dialog.accept());
   await guide.locator('#owgPipelineJourneyOpenProcess').click();
   await page.locator('#owgCatalogStatus').filter({hasText:'Opened immutable revision 1.'}).waitFor();
   assert.equal(await page.getByRole('textbox',{name:'Business goal',exact:true}).inputValue(),'Review the selected renewal');
   await page.getByRole('button',{name:'Move to Implemented',exact:true}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'linked process changed or is unavailable'}).waitFor();
   assert.equal((await page.evaluate(async id=>(await fetch('/v1/automation-pipeline/'+id)).json(),linked.idea_id)).state,'approved');
   await page.locator('#owgPipelineProjectDownload').click();
   await page.locator('#owgPipelineProjects').getByRole('status').filter({hasText:'linked process changed or is unavailable'}).waitFor();
   const linkedAudit=await page.evaluate(async()=>window.axe.run(document.querySelector('#owgPipelineCard'),{
     runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},resultTypes:['violations']}));
   assert.deepEqual(linkedAudit.violations.map(v=>v.id),[]);
   await page.evaluate(async()=>{
     await fetch('/v1/process-catalog/forget',{method:'POST',headers:{'Content-Type':'application/json'},
       body:JSON.stringify({workflow_id:'renewal_review',user_confirmed:true})});
   });
   await page.getByRole('button',{name:'Refresh process status',exact:true}).click();
   await page.locator('#owgPipelineProcessStatus').filter({hasText:'Linked revision is unavailable'}).waitFor();
   await page.locator('#owgPipelineJourney').click();
   await journey.getByText(/Saved process renewal_review · revision 1 · unavailable/).waitFor();
   assert(await guide.locator('#owgPipelineJourneyOpenProcess').isDisabled());
   const [deletedDownload]=await Promise.all([page.waitForEvent('download'),
     page.locator('#owgPipelineJourneyReviewPacket').click()]);
   const deletedPacket=JSON.parse(await fs.readFile(await deletedDownload.path(),'utf8'));
   assert.equal(deletedPacket.process.status,'unavailable');
   assert(deletedPacket.readiness.blockers.includes('process_not_current'));
   assert(await page.locator('#owgPipelineBlocker_process_not_current').isDisabled(),
     'deleted exact revision must not route to a newer or invented process');
   assert.match(await page.locator('#owgPipelineJourneyReadiness').textContent(),/Unavailable for this historical or uncheckable reference/);
   await page.locator('#owgPipelineJourneyPriorPacket').setInputFiles({
     name:'original-review.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(handoffPacket))
   });
   await page.locator('#owgPipelineJourneyComparePacket').click();
   await page.locator('#owgPipelineJourneyCompareResult').getByText(/Recorded fields changed since the saved packet/).waitFor();
   assert(await page.locator('#owgPipelineJourneyDriftActions').getByRole('button',{name:'Inspect exact saved process revision'}).isDisabled(),
     'unavailable process cannot be silently replaced with a newer revision');
   const writesAfterDeletion=guidedWrites;
   await page.locator('#owgPipelineJourneyComparePacket').click();
   await page.locator('#owgPipelineJourneyCompareResult').getByText(/Recorded fields changed since the saved packet/).waitFor();
   assert.equal(guidedWrites,writesAfterDeletion,'read-only comparison after source deletion must not write');


   assert(await page.getByRole('button',{name:'Open linked saved process',exact:true}).isDisabled());
   // Two real immutable project exports from distinct approved idea revisions.
   // The comparison is an explicit read-only dashboard action, not a synthetic
   // fixture or an agent deployment.
   await page.evaluate(async()=>{
     const process_model={goal:'Review a comparison case',baseline_source:'user_declared',
       baseline_coverage:'user_declared_design',baseline_path:['Review'],
       activities:[{id:'review',label:'Review'}],transitions:[],
       entry_activity_id:'review',terminal_activity_ids:['review'],
       outcome_expectations:[{terminal_activity_id:'review',operation:'github_pr_merged',user_confirmed:true}]};
     const response=await fetch('/v1/process-catalog',{method:'POST',
       headers:{'Content-Type':'application/json'},
       body:JSON.stringify({workflow_id:'project_comparison_review',title:'Project comparison review',
         process_model,user_confirmed:true,expected_revision:0})});
     if(!response.ok)throw new Error('Could not create saved comparison process: '+response.status);
   });
   await page.getByRole('button',{name:'Load saved designs',exact:true}).click();
   // The catalog still holds the earlier unsaved goal edit; replacing it asks for confirmation.
   page.once('dialog',dialog=>dialog.accept());
   await page.locator('#owgCatalogList').getByRole('button',{name:'Project comparison review · r1',exact:true}).click();
   await page.getByRole('button',{name:'Add saved revision to automation pipeline',exact:true}).click();
   await page.locator('#owgPipelineProcessStatus').filter({hasText:'Current saved revision'}).waitFor();
   await page.getByRole('button',{name:'Move to Assessing',exact:true}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Moved to Assessing.'}).waitFor();
   for(const key of ['rules_based','structured_inputs','process_stability','digital_inputs','low_exception_rate'])
     await page.locator('#owgPipelineQ_'+key).selectOption('4');
   await page.locator('#owgPipelineCases').fill('100');
   await page.locator('#owgPipelineMinutes').fill('10');
   await page.locator('#owgPipelineShare').fill('50');
   await page.locator('#owgPipelineAssess').click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Assessment saved.'}).waitFor();
   await page.getByRole('button',{name:'Move to Approved',exact:true}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Moved to Approved.'}).waitFor();
   const [baselineExport,baselineResponse]=await Promise.all([
     page.waitForEvent('download'),
     page.waitForResponse(r=>r.url().endsWith('/agent-project')&&r.request().method()==='POST'),
     page.locator('#owgPipelineProjectDownload').click()
   ]);
   await fs.readFile(await baselineExport.path());
   const baselineId=baselineResponse.headers()['x-owg-project-id'];
   await page.locator('#owgPipelineProjects').getByRole('status').filter({hasText:'Project downloaded.'}).waitFor();
   await page.locator('#owgPipelineMinutes').fill('8');
   await page.locator('#owgPipelineAssess').click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Approval cleared; review the new assessment.'}).waitFor();
   await page.getByRole('button',{name:'Move to Approved',exact:true}).click();
   await page.locator('#owgPipelineStatus').filter({hasText:'Moved to Approved.'}).waitFor();
   const [candidateExport,candidateResponse]=await Promise.all([
     page.waitForEvent('download'),
     page.waitForResponse(r=>r.url().endsWith('/agent-project')&&r.request().method()==='POST'),
     page.locator('#owgPipelineProjectDownload').click()
   ]);
   await fs.readFile(await candidateExport.path());
   const candidateId=candidateResponse.headers()['x-owg-project-id'];
   assert.notEqual(baselineId,candidateId,'different approved revisions create different pinned projects');
   await page.locator('#owgPipelineProjects').getByRole('status').filter({hasText:'Project downloaded.'}).waitFor();
   await page.locator('#owgPipelineJourney').click();
   await page.locator('#owgPipelineProjectComparison').waitFor();
   // Real backend process + approved opportunity + two immutable exported projects.
   // Read-only dependency coverage is a reviewer aid, not an authorization.
   let dependencyWrites=0;
   const observeDependency=request=>{
     if(request.url().startsWith(base+'/v1/')&&!['GET','HEAD','OPTIONS'].includes(request.method()))
       dependencyWrites++;
   };
   page.on('request',observeDependency);
   await page.locator('#owgPipelineJourneyProject').selectOption(candidateId);
   await page.locator('#owgPipelineDependencyReview').focus();
   await page.keyboard.press('Enter');
   const dependencyPanel=page.locator('#owgPipelineDependencyResult');
   await dependencyPanel.getByText('Evidence dependency and coverage review').waitFor();
   assert.equal(await dependencyPanel.locator('tbody tr').count(),7);
   assert.match(await dependencyPanel.locator('tbody tr').filter({hasText:'Dataset / cohort origin'}).textContent(),/missing/);
   assert.match(await dependencyPanel.locator('tbody tr').filter({hasText:'Immutable agent project export'}).textContent(),/Earlier unresolved basis: dataset/);
   assert.match(await dependencyPanel.textContent(),/independent outcome and execution gates remain unverified/i);
   const [dependencyDownload]=await Promise.all([
     page.waitForEvent('download'),
     dependencyPanel.locator('#owgPipelineDependencyDownload').click()
   ]);
   assert.equal(dependencyDownload.suggestedFilename(),'owg-handoff-dependency-review.json');
   const dependencyArtifact=JSON.parse(await fs.readFile(await dependencyDownload.path(),'utf8'));
   assert.equal(dependencyArtifact.format,'openworkgraph.handoff-dependency-review.v1');
   assert.equal(dependencyArtifact.scope,'read_only_human_review');
   assert.equal(dependencyArtifact.project_id,candidateId);
   assert.equal(dependencyArtifact.execution_authorized,false);
   assert.equal(dependencyArtifact.source_read_authorized,false);
   assert.equal(dependencyArtifact.handoff_review_complete,false);
   assert.equal(dependencyArtifact.verified_business_outcomes,false);
   assert.equal(dependencyArtifact.coverage.stages,7);
   assert.equal(dependencyArtifact.coverage.upstream_basis_current,false);
   assert(dependencyArtifact.stages.find(s=>s.id==='project').affected_by.includes('dataset'));
   assert(dependencyArtifact.stages.find(s=>s.id==='reports').affected_by.includes('dataset'),
     'incomplete source coverage propagates through a recorded project to its reports');
   assert(dependencyArtifact.stages.find(s=>s.id==='source_checks').affected_by.includes('dataset'));
   assert(!JSON.stringify(dependencyArtifact).includes('PRIVATE_RAW_CASE_VALUE'));
   assert(!JSON.stringify(dependencyArtifact).includes('owg:r:'));
   const dependencyAudit=await page.evaluate(async()=>window.axe.run(
     document.querySelector('#owgPipelineDependencyResult'),
     {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},
       resultTypes:['violations']}));
   assert.deepEqual(dependencyAudit.violations.map(v=>v.id),[]);
   await page.locator('#owgPipelineJourneyProject').selectOption(baselineId);
   assert.equal(await page.locator('#owgPipelineDependencyResult tbody tr').count(),0,
     'switching project must discard old dependency evidence');
   await page.locator('#owgPipelineDependencyReview').click();
   assert.match(await page.locator('#owgPipelineDependencyResult tbody tr')
     .filter({hasText:'Immutable agent project export'}).textContent(),/historical/);
   const dependencyRefusal=await page.evaluate(()=>{
     const model=window.__owgPipelineModel;
     const sha=x=>x.repeat(64);
     const journey={
       idea:{idea_id:'i',revision:2,state:'approved'},
       process_status:{status:'changed',process_reference:{
         workflow_id:'w',revision:1,content_sha256:sha('a')}},
       dataset_origins:[{status:'unavailable',source_content_sha256:sha('b'),selection_sha256:sha('c')}],
       projects:[{project_id:'p',idea_revision:1,idea_revision_is_current:false,
         spec_sha256:sha('d'),archive_sha256:sha('e'),
         reported_specifications:[{status:'matching_reported_specification',reported_run_count:4}],
         source_check_exports:{count:1,last_document_sha256:sha('f')}}]
     };
     const review=model.handoffDependencyReview(journey,'p','i','2026-11-02T00:00:00Z');
     let wrongProjectRejected=false;
     try{model.handoffDependencyReview(journey,'another','i','2026-11-02T00:00:00Z');}
     catch{wrongProjectRejected=true;}
     return {wrongProjectRejected,coverage:review.coverage,
       process:review.stages.find(s=>s.id==='process'),
       project:review.stages.find(s=>s.id==='project'),
       report:review.stages.find(s=>s.id==='reports'),
       outcome:review.stages.find(s=>s.id==='outcomes')};
   });
   assert(dependencyRefusal.wrongProjectRejected,'unavailable exact project must refuse');
   assert.equal(dependencyRefusal.process.status,'needs_review');
   assert.equal(dependencyRefusal.project.status,'historical');
   assert(dependencyRefusal.project.affected_by.includes('dataset'));
   assert(dependencyRefusal.project.affected_by.includes('process'));
   assert.equal(dependencyRefusal.report.status,'customer_reported_only');
   assert.equal(dependencyRefusal.outcome.status,'unverified');
   assert.equal(dependencyRefusal.coverage.upstream_basis_current,false);
   assert.equal(dependencyWrites,0,'dependency review, download and project navigation never write');
   page.off('request',observeDependency);
   const comparePanel=page.locator('#owgPipelineProjectComparison');
   assert(await comparePanel.locator('#owgPipelineCompareProjects').isEnabled());
   let comparisonWrites=0;
   const observeComparison=request=>{
     if(request.url().startsWith(base+'/v1/')&&!['GET','HEAD','OPTIONS'].includes(request.method()))
       comparisonWrites++;
   };
   page.on('request',observeComparison);
   await comparePanel.locator('#owgPipelineCompareBaseline').selectOption(baselineId);
   await comparePanel.locator('#owgPipelineCompareCandidate').selectOption(candidateId);
   await comparePanel.locator('#owgPipelineCompareProjects').focus();
   await page.keyboard.press('Enter');
   await comparePanel.locator('#owgPipelineProjectComparisonResult')
     .filter({hasText:/recorded artifact\/metadata differences/}).waitFor();
   const comparisonRows=comparePanel.locator('#owgPipelineProjectComparisonResult > .table-wrap tbody tr');
   assert.equal(await comparisonRows.count(),7);
   assert.match(await comparisonRows.filter({hasText:'Idea revision'}).first().textContent(),/Changed/);
   // Only the idea assessment changed; the specification comes from the same saved process
   // revision and is identical, while the ZIP records the new idea revision.
   assert.match(await comparisonRows.filter({hasText:'Specification SHA-256'}).textContent(),/Matching recorded field/);
   assert.match(await comparisonRows.filter({hasText:'ZIP SHA-256'}).textContent(),/Changed/);
   assert.match(await comparisonRows.filter({hasText:'Reported specification status counts'}).textContent(),/None recorded/);
   assert.match(await comparePanel.textContent(),/Execution and business outcomes remain unverified/);
   // Functional comparison of actual exported projects' outstanding review
   // requirements; no approval or execution is inferred from a disappearing check.
   const readinessPanel=comparePanel.locator('#owgPipelineProjectReadinessDelta');
   await readinessPanel.getByText('Human handoff review changes').waitFor();
   assert.equal(await readinessPanel.locator('tbody tr').count(),7);
   assert.match(await readinessPanel.textContent(),/No longer reported \(not independently resolved\)/);
   assert.match(await readinessPanel.locator('tbody tr')
     .filter({hasText:'Immutable agent project export'}).textContent(),/historical.*artifact recorded.*Changed/s);
   const [readinessDownload]=await Promise.all([
     page.waitForEvent('download'),
     (async()=>{
       await readinessPanel.locator('#owgPipelineProjectReadinessDownload').focus();
       await page.keyboard.press('Enter');
     })()
   ]);
   const readinessJson=await fs.readFile(await readinessDownload.path(),'utf8');
   assert(Buffer.byteLength(readinessJson)<=65536);
   const readinessRecord=JSON.parse(readinessJson);
   assert.equal(readinessRecord.format,'openworkgraph.project-handoff-readiness-comparison.v1');
   assert.equal(readinessRecord.baseline.project_id,baselineId);
   assert.equal(readinessRecord.candidate.project_id,candidateId);
   assert.equal(readinessRecord.execution_authorized,false);
   assert.equal(readinessRecord.source_read_authorized,false);
   assert.equal(readinessRecord.verified_execution,false);
   assert.equal(readinessRecord.verified_business_outcomes,false);
   assert.equal(readinessRecord.handoff_review_complete,false);
   assert.equal(readinessRecord.stages.length,7);
   assert(readinessRecord.stages.some(stage=>stage.id==='project'&&stage.changed));
   assert(readinessRecord.blockers.no_longer_reported.includes('project_uses_historical_idea_revision'));
   assert(!readinessJson.includes('PRIVATE_RAW_CASE_VALUE'));
   assert(!readinessJson.includes('owg:r:'));
   const readinessAudit=await page.evaluate(async()=>window.axe.run(
     document.querySelector('#owgPipelineProjectReadinessDelta'),
     {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},
       resultTypes:['violations']}));
   assert.deepEqual(readinessAudit.violations.map(v=>v.id),[]);
   await comparePanel.getByRole('button',{name:'Inspect baseline exact project'}).focus();
   await page.keyboard.press('Enter');
   assert.equal(await page.locator('#owgPipelineJourneyProject').inputValue(),baselineId);
   assert.match(await page.locator('#owgPipelineJourneyArtifact').textContent(),/historical idea revision/);
   assert.equal(await comparePanel.getByRole('button',{name:'Inspect candidate exact project'}).count(),0,
     'changing the selected project invalidates old comparison navigation');
   await comparePanel.locator('#owgPipelineCompareProjects').click();
   await comparePanel.getByRole('button',{name:'Inspect candidate exact project'}).click();
   assert.equal(await page.locator('#owgPipelineJourneyProject').inputValue(),candidateId);
   assert.equal(await page.locator('#owgPipelineSourceConsent').count(),0,
     'comparison never opens source consent');
   await comparePanel.locator('#owgPipelineCompareCandidate').selectOption(baselineId);
   await comparePanel.locator('#owgPipelineCompareProjects').click();
   await comparePanel.locator('#owgPipelineProjectComparisonResult')
     .filter({hasText:'Select two different recorded projects.'}).waitFor();
   assert.equal(await comparePanel.locator('tbody tr').count(),0);
   const refusal=await page.evaluate(()=>{
     const model=window.__owgPipelineModel;
     const project={project_id:'a',idea_revision:1,idea_revision_is_current:true,
       spec_sha256:'a'.repeat(64),archive_sha256:'b'.repeat(64),
       reported_specifications:[],source_check_exports:{count:0,last_document_sha256:null}};
     const data={projects:[project,{...project,project_id:'b'}],projects_truncated:true};
     try{model.compareRecordedProjects(data,'a','b');return false;}catch{return true;}
   });
   assert(refusal,'truncated project list refuses apparently complete comparison');
   const readinessRefusals=await page.evaluate(()=>{
     const model=window.__owgPipelineModel,sha=c=>c.repeat(64);
     const p={project_id:'a',idea_revision:1,idea_revision_is_current:false,
       spec_sha256:sha('a'),archive_sha256:sha('b'),reported_specifications:[],
       source_check_exports:{count:0,last_document_sha256:null}};
     const data={idea:{idea_id:'i',revision:2,state:'approved'},
       process_status:{status:'current',process_reference:{
         workflow_id:'w',revision:1,content_sha256:sha('c')}},
       dataset_origins:[{status:'current',source_content_sha256:sha('d'),
         selection_sha256:sha('e')}],
       projects:[p,{...p,project_id:'b',idea_revision:2,idea_revision_is_current:true}]};
     const run=d=>model.compareProjectHandoffReadiness(d,'a','b','i','2026-11-02T00:00:00Z');
     const normal=run(data);
     let truncatedOrigin=false,truncatedReport=false,wrongProject=false;
     try{run({...data,dataset_origins:Array.from({length:65},()=>data.dataset_origins[0])});}
     catch{truncatedOrigin=true;}
     try{run({...data,projects:[{...p,reported_specifications:Array.from({length:65},()=>({
       status:'matching_reported_specification',reported_run_count:1}))},data.projects[1]]});}
     catch{truncatedReport=true;}
     try{model.compareProjectHandoffReadiness(data,'a','missing','i','2026-11-02T00:00:00Z');}
     catch{wrongProject=true;}
     return {normal,truncatedOrigin,truncatedReport,wrongProject};
   });
   assert(readinessRefusals.truncatedOrigin&&readinessRefusals.truncatedReport&&
     readinessRefusals.wrongProject,'incomplete or wrong-project review comparisons refuse');
   assert(readinessRefusals.normal.blockers.no_longer_reported.includes('project_uses_historical_idea_revision'));
   assert.equal(readinessRefusals.normal.coverage.baseline.stages,7);
   assert.equal(readinessRefusals.normal.coverage.candidate.stages,7);

   const compareAudit=await page.evaluate(async()=>window.axe.run(
     document.querySelector('#owgPipelineProjectComparison'),
     {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},
       resultTypes:['violations']}));
   assert.deepEqual(compareAudit.violations.map(v=>v.id),[]);
   page.off('request',observeComparison);
   assert.equal(comparisonWrites,0,'comparison and pinned-project navigation never write');

   // Real backend, >12 approved opportunities: explicitly review every page,
   // not just the 12 most recently updated ideas. Audit reads must stay GET-only.
   const pagedIdeaIds=await page.evaluate(async()=>{
     const post=async(url,body)=>{
       const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},
         body:JSON.stringify(body)});
       if(!r.ok)throw new Error('Paged audit setup failed: '+url+' '+r.status+' '+await r.text());
       return r.json();
     };
     const ids=[];
     for(let i=0;i<13;i++){
       const created=await post('/v1/automation-pipeline',{
         title:'Paged handoff candidate '+String(i+1).padStart(2,'0'),
         description:'Explicit local portfolio review test',
         source:{kind:'manual',reference:'paged-acceptance'}});
       const assessing=await post('/v1/automation-pipeline/'+created.idea_id+'/transition',
         {to:'assessing',expected_revision:created.revision});
       const assessed=await post('/v1/automation-pipeline/'+created.idea_id+'/assess',{
         ease:{rules_based:4,structured_inputs:4,process_stability:4,
           digital_inputs:4,low_exception_rate:4},
         cases_per_month:10,minutes_per_case:2,eligible_share:0.5,
         compliance_review_needed:false,expected_revision:assessing.revision});
       const approved=await post('/v1/automation-pipeline/'+created.idea_id+'/transition',
         {to:'approved',note:'Human approved for review only',
           expected_revision:assessed.revision});
       if(approved.state!=='approved')throw new Error('Expected approved idea');
       ids.push(created.idea_id);
     }
     return ids;
   });
   // Force a real list refresh even if a previous test left Approved selected.
   await page.locator('#owgPipelineFilter').selectOption('');
   await page.locator('#owgPipelineFilter').selectOption('approved');
   await page.waitForFunction(()=>document.querySelector('#owgPipelinePortfolioAuditPage')?.textContent.includes('Page 1 of 2'));
   assert(await page.locator('#owgPipelinePortfolioAuditPrevious').isDisabled());
   assert(await page.locator('#owgPipelinePortfolioAuditNext').isEnabled());
   let pagedReviewWrites=0;
   const observePagedReview=request=>{
     if(request.method()!=='GET'&&/\/v1\/automation-pipeline/.test(request.url()))
       pagedReviewWrites++;
   };
   page.on('request',observePagedReview);
   await page.locator('#owgPipelinePortfolioAudit').focus();
   await page.keyboard.press('Enter');
   await page.locator('#owgPipelinePortfolioAuditStatus')
     .filter({hasText:'Page 1 of 2 (1–12)'}).waitFor();
   const [firstPageDownload]=await Promise.all([
     page.waitForEvent('download'),page.locator('#owgPipelinePortfolioAuditDownload').click()]);
   const firstPage=JSON.parse(await fs.readFile(await firstPageDownload.path(),'utf8'));
   assert.equal(firstPage.page_number,1);
   assert.equal(firstPage.page_count,2);
   assert.equal(firstPage.page_start_index,1);
   assert.equal(firstPage.page_end_index,12);
   assert.equal(firstPage.reviewed_count,12);
   assert.equal(firstPage.unreviewed_before_count,0);
   assert.equal(firstPage.unreviewed_after_count,firstPage.eligible_count-12);
   assert.equal(firstPage.complete_coverage,false);
   assert.equal(firstPage.execution_authorized,false);
   assert.equal(firstPage.source_read_authorized,false);
   assert.equal(firstPage.verified_business_outcomes,false);
   assert.match(await page.locator('#owgPipelinePortfolioCumulativeStatus').textContent(),
     /1 of 2 pages explicitly reviewed/);
   const [partialCombinedDownload]=await Promise.all([
     page.waitForEvent('download'),
     page.locator('#owgPipelinePortfolioCombinedDownload').click()]);
   const partialCombined=JSON.parse(await fs.readFile(await partialCombinedDownload.path(),'utf8'));
   assert.equal(partialCombined.format,'openworkgraph.portfolio-handoff-multipage-review.v1');
   assert.deepEqual(partialCombined.reviewed_page_numbers,[1]);
   assert.deepEqual(partialCombined.unreviewed_page_numbers,[2]);
   assert.equal(partialCombined.reviewed_count,12);
   assert.equal(partialCombined.complete_coverage,false);
   assert.equal(partialCombined.execution_authorized,false);
   assert.equal(partialCombined.source_read_authorized,false);
   assert.equal(partialCombined.verified_business_outcomes,false);
   await page.locator('#owgPipelinePortfolioAuditNext').focus();
   await page.keyboard.press('Enter');
   await page.locator('#owgPipelinePortfolioAuditStatus')
     .filter({hasText:'Page 2 of 2 (13–'}).waitFor();
   assert(await page.locator('#owgPipelinePortfolioAuditNext').isDisabled());
   assert(await page.locator('#owgPipelinePortfolioAuditPrevious').isEnabled());
   const [secondPageDownload]=await Promise.all([
     page.waitForEvent('download'),page.locator('#owgPipelinePortfolioAuditDownload').click()]);
   const secondPage=JSON.parse(await fs.readFile(await secondPageDownload.path(),'utf8'));
   assert.equal(secondPage.page_number,2);
   assert.equal(secondPage.page_start_index,13);
   assert.equal(secondPage.page_end_index,secondPage.eligible_count);
   assert.equal(secondPage.unreviewed_before_count,12);
   assert.equal(secondPage.unreviewed_after_count,0);
   assert.equal(secondPage.omitted_count,12);
   assert.equal(secondPage.complete_coverage,false);
   assert.equal(new Set([...firstPage.items,...secondPage.items].map(x=>x.idea_id)).size,
     firstPage.eligible_count,'no opportunity duplicated or omitted between pages');
   for(const id of pagedIdeaIds)
     assert([...firstPage.items,...secondPage.items].some(item=>item.idea_id===id));
   assert.equal(pagedReviewWrites,0,'reviewing and downloading pages must never write');
   const [combinedDownload]=await Promise.all([
     page.waitForEvent('download'),
     page.locator('#owgPipelinePortfolioCombinedDownload').focus().then(()=>page.keyboard.press('Enter'))]);
   const combined=JSON.parse(await fs.readFile(await combinedDownload.path(),'utf8'));
   assert.deepEqual(combined.reviewed_page_numbers,[1,2]);
   assert.deepEqual(combined.unreviewed_page_numbers,[]);
   assert.equal(combined.reviewed_count,firstPage.eligible_count);
   assert.equal(combined.unreviewed_count,0);
   assert.equal(combined.pages.length,2);
   assert.equal(combined.pages[0].start_index,1);
   assert.equal(combined.pages[1].start_index,13);
   assert(combined.pages.every(p=>typeof p.reviewed_at==='string'&&p.reviewed_at.includes('T')));
   assert.equal(combined.complete_coverage,false,
     'missing projects must not become complete evidence just because both pages were read');
   assert.equal(combined.verified_execution,false);
   assert.equal(combined.verified_business_outcomes,false);
   assert.equal(new Set(combined.pages.flatMap(p=>p.items.map(i=>i.idea_id))).size,
     firstPage.eligible_count);
   const invalidCombined=await page.evaluate(()=>{
     const combine=window.__owgPipelineModel.combinedPortfolioHandoffReview;
     const ids=[{idea_id:'same'},{idea_id:'same'}];
     const wrong=new Map([[1,{reviewed_at:'2026-11-02T22:00:00Z',
       items:[{idea_id:'wrong',status:'human_review_required'}]}]]);
     const fails=(basis,pages)=>{try{combine(basis,pages,'now');return false;}catch{return true;}};
     return [fails(ids,new Map()),fails([{idea_id:'expected'}],wrong)];
   });
   assert.deepEqual(invalidCombined,[true,true],
     'duplicate identities and mismatched page records must refuse combination');


   // Triage only the authenticated local pages explicitly reviewed above.
   const triageModel=await page.evaluate(record=>{
     const triage=window.__owgPipelineModel.portfolioReviewTriage;
     const eligible=record.pages.flatMap(p=>p.items.map(item=>({idea_id:item.idea_id})));
     const pages=new Map(record.pages.map(p=>[p.page_number,{
       reviewed_at:p.reviewed_at,items:p.items}]));
     const all=triage(eligible,pages);
     const missing=triage(eligible,pages,'no_recorded_project');
     const partial=triage(eligible,new Map([[1,pages.get(1)]]));
     const rejects=(key,limit,p=pages)=>{
       try{triage(eligible,p,key,limit);return false;}catch{return true;}
     };
     const forged=new Map([[1,{reviewed_at:pages.get(1).reviewed_at,
       items:pages.get(1).items.map((item,i)=>i===0?{
         ...item,blockers:['unrecognized_authorization_grant']}:item)}],
       [2,pages.get(2)]]);
     const twentyFive=Array.from({length:25},(_,i)=>({idea_id:'synthetic-'+i}));
     const syntheticPages=new Map([1,2,3].map((n,i)=>[n,{
       reviewed_at:'2026-11-03T00:00:00Z',
       items:twentyFive.slice(i*12,i*12+12).map(x=>({
         ...x,status:'no_export',project_id:null,blockers:['no_recorded_project']}))}]));
     const capped=triage(twentyFive,syntheticPages,'no_recorded_project');
     return {all,missing,partial,capped,
       invalidFilter:rejects('not_a_real_blocker',24),
       invalidLimit:rejects('all',25),
       forgedRefused:rejects('all',24,forged)};
   },combined);
   assert.equal(triageModel.all.matching_count,combined.reviewed_count);
   assert.equal(triageModel.all.unreviewed_count,0);
   assert.equal(triageModel.partial.reviewed_count,12);
   assert.equal(triageModel.partial.unreviewed_count,combined.reviewed_count-12);
   assert.equal(triageModel.missing.matching_count,
     combined.pages.flatMap(p=>p.items).filter(item=>item.status==='no_export').length);
   assert.equal(triageModel.capped.matching_count,25);
   assert.equal(triageModel.capped.items.length,24);
   assert.equal(triageModel.capped.omitted_count,1);
   assert.equal(triageModel.all.execution_authorized,false);
   assert.equal(triageModel.all.source_read_authorized,false);
   assert.equal(triageModel.all.verified_business_outcomes,false);
   assert(triageModel.invalidFilter&&triageModel.invalidLimit&&triageModel.forgedRefused);
   // Search is restricted to explicitly reviewed pages, applied before the 24-row cap.
   const searched=await page.evaluate(record=>{
     const triage=window.__owgPipelineModel.portfolioReviewTriage;
     const eligible=record.pages.flatMap(p=>p.items.map(item=>({
       idea_id:item.idea_id,title:'Reviewed candidate '+item.idea_id
     })));
     const pages=new Map(record.pages.map(p=>[p.page_number,{
       reviewed_at:p.reviewed_at,items:p.items
     }]));
     const id=eligible[0].idea_id;
     const exact=triage(eligible,pages,'all',24,id);
     const title=triage(eligible,pages,'all',24,'REVIEWED CANDIDATE '+id);
     const absent=triage(eligible,new Map([[1,pages.get(1)]]),'all',24,
       eligible.at(-1).idea_id);
     let invalid=false;
     try{triage(eligible,pages,'all',24,'x'.repeat(129));}catch{invalid=true;}
     return {id,exact,title,absent,invalid};
   },combined);
   assert(searched.exact.items.some(item=>item.idea_id===searched.id));
   assert(searched.title.items.some(item=>item.idea_id===searched.id));
   assert.equal(searched.absent.matching_count,0);
   assert(searched.invalid);
   assert.equal(searched.exact.execution_authorized,false);
   assert.equal(searched.exact.source_read_authorized,false);
   // Human inspection is an ephemeral local annotation, not a cleared blocker or approval.
   const firstPilotInspection=page.locator('#owgPipelinePortfolioTriageRows input[type="checkbox"]').first();
   assert(await firstPilotInspection.isVisible());
   await firstPilotInspection.focus();
   await page.keyboard.press('Space');
   assert(await firstPilotInspection.isChecked());
   const inspectedIdeaId=combined.pages.flatMap(p=>p.items)[0].idea_id;
   const followUp=page.locator('#owgPipelinePortfolioTriageRows select[aria-label^="Local pilot follow-up"]').first();
   assert(await followUp.isEnabled());
   await followUp.focus();
   await followUp.selectOption('supervised_trial_candidate');
   assert.equal(await followUp.inputValue(),'supervised_trial_candidate');
   const [pilotWorklistDownload]=await Promise.all([
     page.waitForEvent('download'),
     page.locator('#owgPipelinePortfolioPilotWorklist').focus().then(()=>page.keyboard.press('Enter'))]);
   const pilotWorklist=JSON.parse(await fs.readFile(await pilotWorklistDownload.path(),'utf8'));
   assert.equal(pilotWorklist.format,'openworkgraph.pilot-handoff-worklist.v2');
   assert.equal(pilotWorklist.rows.length,combined.reviewed_count);
   assert.equal(pilotWorklist.rows.filter(row=>row.inspected_locally).length,1);
   assert.equal(pilotWorklist.rows.find(row=>row.idea_id===inspectedIdeaId)?.inspected_locally,true);
   assert.equal(pilotWorklist.rows.find(row=>row.idea_id===inspectedIdeaId)?.follow_up_disposition,
     'supervised_trial_candidate');
   assert(pilotWorklist.rows.filter(row=>row.idea_id!==inspectedIdeaId)
     .every(row=>row.follow_up_disposition===null));
   assert.equal(pilotWorklist.human_approval_granted,false);
   assert.equal(pilotWorklist.verified_execution,false);
   await firstPilotInspection.focus();
   await page.keyboard.press('Space');
   assert(await followUp.isDisabled());
   const [clearedDownload]=await Promise.all([
     page.waitForEvent('download'),page.locator('#owgPipelinePortfolioPilotWorklist').click()]);
   const cleared=JSON.parse(await fs.readFile(await clearedDownload.path(),'utf8'));
   assert.equal(cleared.rows.find(row=>row.idea_id===inspectedIdeaId).follow_up_disposition,null);
   assert.equal(cleared.rows.find(row=>row.idea_id===inspectedIdeaId).inspected_locally,false);
   assert.equal(pilotWorklist.execution_authorized,false);
   assert.equal(pilotWorklist.source_read_authorized,false);
   assert.equal(pilotWorklist.verified_business_outcomes,false);
   assert(pilotWorklist.rows.every(row=>Array.isArray(row.outstanding_checks)&&
     row.outstanding_checks.length>0));
   assert.equal(pagedReviewWrites,0,'pilot worklist must remain read-only');
   assert(await page.locator('#owgPipelinePortfolioTriageSearch').isVisible());
   await page.locator('#owgPipelinePortfolioTriageSearch').fill('no-such-reviewed-opportunity');
   assert.equal(await page.locator('#owgPipelinePortfolioTriageRows tbody tr').count(),0);
   await page.locator('#owgPipelinePortfolioTriageSearch').fill('');
   assert(await page.locator('#owgPipelinePortfolioTriageFilter').isEnabled());
   await page.locator('#owgPipelinePortfolioTriageFilter').selectOption('no_recorded_project');
   assert.match(await page.locator('#owgPipelinePortfolioTriageSummary').textContent(),
     new RegExp(triageModel.missing.matching_count+' matching opportunities'));
   assert.equal(await page.locator('#owgPipelinePortfolioTriageRows tbody tr').count(),
     triageModel.missing.items.length);
   await page.locator('#owgPipelinePortfolioTriageRows tbody button').first().focus();
   await page.keyboard.press('Enter');
   await page.locator('#owgPipelineDetail h3').filter({hasText:/Paged handoff candidate/}).waitFor();
   assert.equal(pagedReviewWrites,0,'triage navigation and filtering must not write');
   if(combined.pages.some(p=>p.items.some(item=>item.status==='human_review_required'))){
     await page.locator('#owgPipelinePortfolioTriageFilter')
       .selectOption('execution_and_business_outcomes_unverified');
     await page.locator('#owgPipelinePortfolioTriageRows tbody button').first().click();
     await page.locator('#owgPipelineJourneyProject').waitFor();
     await page.locator('#owgPipelineBlockerItem_execution_and_business_outcomes_unverified').waitFor();
     assert.equal(await page.evaluate(()=>document.activeElement?.id),
       'owgPipelineBlockerItem_execution_and_business_outcomes_unverified');
     assert.equal(pagedReviewWrites,0);
   }

   // Switching pages immediately revokes the prior page's export and row actions.
   // A held response from the previous page cannot repopulate the new page.
   let heldPageRoute,notifyHeld;
   const routeHeld=new Promise(resolve=>{notifyHeld=resolve;});
   await page.route('**/v1/automation-pipeline/*/journey',async route=>{
     if(!heldPageRoute){heldPageRoute=route;notifyHeld();}
     else await route.continue();
   });
   await page.locator('#owgPipelinePortfolioAuditPrevious').click();
   await routeHeld;
   assert.equal(await page.locator('#owgPipelinePortfolioAuditDownload').count(),0);
   await page.locator('#owgPipelinePortfolioAuditNext').click();
   await page.locator('#owgPipelinePortfolioAuditStatus')
     .filter({hasText:'Page 2 of 2 (13–'}).waitFor();
   // Superseded page fetch may already be aborted; releasing the held route
   // must not turn a correctly cancelled request into a test failure.
   await heldPageRoute.continue().catch(()=>{});
   await page.unroute('**/v1/automation-pipeline/*/journey');
   assert.match(await page.locator('#owgPipelinePortfolioAuditPage').textContent(),/Page 2 of 2/);
   assert.equal(await page.locator('#owgPipelinePortfolioAuditResults tbody tr').count(),
     secondPage.reviewed_count,'stale previous-page response must not render');
   const pagedAxe=await page.evaluate(async()=>window.axe.run(
     document.querySelector('#owgPipelinePortfolioAuditSection'),
     {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},
       resultTypes:['violations']}));
   assert.deepEqual(pagedAxe.violations.map(v=>v.id),[]);
   page.off('request',observePagedReview);
   assert.equal(pagedReviewWrites,0);
   await page.locator('#owgPipelineSearch').fill('changed filter invalidates review');
   assert(await page.locator('#owgPipelinePortfolioTriageFilter').isDisabled());
   assert(await page.locator('#owgPipelinePortfolioPilotWorklist').isDisabled());
   assert.equal(await page.locator('#owgPipelinePortfolioTriageRows tbody tr').count(),0);
   assert(await page.locator('#owgPipelinePortfolioCombinedDownload').isDisabled());
   assert.match(await page.locator('#owgPipelinePortfolioCumulativeStatus').textContent(),
     /0 of 2 pages explicitly reviewed/);
   assert.equal(await page.locator('#owgPipelinePortfolioAuditResults tbody tr').count(),0);
   await page.locator('#owgPipelineSearch').fill('');
   assert(await page.locator('#owgPipelinePortfolioCombinedDownload').isDisabled());
   assert.equal(pagedReviewWrites,0,'combined export and invalidation must not write');

   // AI proposal -> idea: the server re-runs the citation review on the uploaded files.
   const proposalFixture=spawnSync(python,['-c',[
     'import json,sys; sys.path.insert(0,"tests")',
     'from test_external_ai_proposal import evidence, proposal',
     'b=evidence()',
     'b["executions"]=[{"execution_id":r,"family_key":"family:demo","started_at":"2026-01-0%dT09:00:00Z"%(i+1),"ended_at":"2026-01-0%dT09:10:00Z"%(i+1),"steps":["mail","crm"]} for i,r in enumerate(["run-a","run-b"])]',
     'print(json.dumps({"evidence":b,"proposal":proposal(b)}))'].join('\n')],{encoding:'utf8'});
   assert.equal(proposalFixture.status,0,proposalFixture.stderr);
   const {evidence:proposalEvidence,proposal:aiProposal}=JSON.parse(proposalFixture.stdout);
   const jsonFile=(name,value)=>({name,mimeType:'application/json',buffer:Buffer.from(JSON.stringify(value))});
   await page.locator('#owgPipelineProposalSection summary').click();
   await page.locator('#owgPipelineProposalTitle').fill('Proposal idea');
   await page.locator('#owgPipelineProposalEvidence').setInputFiles(jsonFile('WORKFLOW_EVIDENCE.json',proposalEvidence));
   await page.locator('#owgPipelineProposalFile').setInputFiles(jsonFile('proposal.json',{...aiProposal,evidence_sha256:'0'.repeat(64)}));
   await page.locator('#owgPipelineProposalAdd').click();
   await page.locator('#owgPipelineProposalStatus').filter({hasText:'proposal review refused'}).waitFor();
   await page.locator('#owgPipelineProposalFile').setInputFiles(jsonFile('proposal.json',aiProposal));
   await page.locator('#owgPipelineProposalAdd').click();
   await page.locator('#owgPipelineProposalStatus').filter({hasText:'Idea added.'}).waitFor();
   const proposalReview=page.locator('#owgPipelineProposalReview');
   await proposalReview.waitFor();
   assert.match(await proposalReview.textContent(),/Citation check passed: 1 cited events/);
   assert.match(await proposalReview.textContent(),/Claims, policy and approvals are not verified/);
   // Drift check reads later local evidence only; it changes neither the review nor the idea.
   const beforeDrift=await page.evaluate(async()=>(await (await fetch('/v1/automation-pipeline')).json()).ideas.map(i=>i.revision));
   await proposalReview.locator('#owgPipelineDriftCheck').click();
   await proposalReview.locator('#owgPipelineDriftResult').filter({hasText:'related run(s) observed since the reviewed evidence'}).waitFor();
   assert.match(await proposalReview.locator('#owgPipelineDriftResult').textContent(),/No drift does not prove the process is unchanged/);
   await page.route('**/evidence-drift',route=>route.fulfill({json:{related_runs:3,runs_with_new_step_sequence:1,new_step_sequence_count:1,
     new_step_sequence_execution_ids:['execution:'+'d'.repeat(16)],source_limit_reached:false}}));
   await proposalReview.locator('#owgPipelineDriftCheck').click();
   await proposalReview.locator('#owgPipelineDriftIds').filter({hasText:'execution:'+'d'.repeat(16)}).waitFor();
   assert.match(await proposalReview.locator('#owgPipelineDriftResult').textContent(),/Consider re-reviewing the proposal/);
   await page.unroute('**/evidence-drift');
   await page.locator('#owgPipelineDriftAll').click();
   await page.locator('#owgPipelineDriftAllResult').filter({hasText:'Proposal idea: '}).waitFor();
   assert.match(await page.locator('#owgPipelineDriftAllResult').textContent(),/no drift does not prove the process is unchanged/);
   await page.locator('#owgPipelineDriftAllResult').getByRole('button',{name:'Open idea Proposal idea'}).click();
   await page.locator('#owgPipelineDetail h3').filter({hasText:'Proposal idea'}).waitFor();
   assert.deepEqual(await page.evaluate(async()=>(await (await fetch('/v1/automation-pipeline')).json()).ideas.map(i=>i.revision)),beforeDrift);
   // A revised proposal becomes a new idea linked to this one; this idea's decision is left alone.
   await proposalReview.locator('#owgPipelineProposalRevise').click();
   assert.equal(await page.evaluate(()=>document.activeElement?.id),'owgPipelineProposalTitle');
   assert.match(await page.locator('#owgPipelineProposalRevises').textContent(),/Revises “Proposal idea”/);
   await page.locator('#owgPipelineProposalTitle').fill('Proposal idea v2');
   await page.locator('#owgPipelineProposalEvidence').setInputFiles(jsonFile('WORKFLOW_EVIDENCE.json',proposalEvidence));
   await page.locator('#owgPipelineProposalFile').setInputFiles(jsonFile('proposal.json',aiProposal));
   await page.locator('#owgPipelineProposalAdd').click();
   await page.locator('#owgPipelineProposalStatus').filter({hasText:'Idea added.'}).waitFor();
   await page.locator('#owgPipelineDetail h3').filter({hasText:'Proposal idea v2'}).waitFor();
   assert.match(await page.locator('#owgPipelineProposalReview').textContent(),/Revises an earlier idea/);
   assert(await page.locator('#owgPipelineProposalRevises').isHidden());
   const revised=(await page.evaluate(async()=>(await fetch('/v1/automation-pipeline')).json())).ideas;
   const earlierIdea=revised.find(i=>i.title==='Proposal idea'),laterIdea=revised.find(i=>i.title==='Proposal idea v2');
   assert.equal(earlierIdea.superseded_by,laterIdea.idea_id);assert.equal(laterIdea.supersedes.idea_id,earlierIdea.idea_id);

   // Planning: a cost range and an hourly cost of the human work feed the ranking.
   await page.locator('#owgPipelinePlanning').waitFor();
   await page.locator('#owgPlanBudget').fill('1000');
   await page.locator('#owgPlanBudgetHigh').fill('3000');
   await page.locator('#owgPlanCurrency').fill('eur');
   await page.locator('#owgPlanHourly').fill('50');
   await page.locator('#owgPlanRiskAdd').click();
   await page.locator('#owgPlanRisk_0_description').fill('Wrong refund amount');
   await page.locator('#owgPlanRisk_0_impact').selectOption('high');
   await page.locator('#owgPlanSave').click();
   await page.locator('#owgPlanStatus').filter({hasText:'Planning saved.'}).waitFor();

   // A proposal idea links once to a saved process; it can then take a shadow evaluation.
   await page.locator('#owgPipelineProcessLinkLoad').click();
   await page.locator('#owgPipelineProcessLinkPick').waitFor();
   await page.locator('#owgPipelineProcessLinkSave').click();
   await page.locator('#owgPipelineShadow').waitFor();
   assert.equal(await page.locator('#owgPipelineProcessLink').count(),0);

   // Implementation ranking: provenance columns, unknowns and CSV export (#1663).
   await page.locator('#owgPipelineRanking').click();
   await page.locator('#owgPipelineRankingTable').waitFor();
   const plannedRow=page.locator('#owgPipelineRankingTable tbody tr').filter({hasText:'Cost 1,000–3,000 EUR'});
   await plannedRow.waitFor();
   assert.match(await plannedRow.textContent(),/50 EUR per hour/);
   assert.match(await plannedRow.textContent(),/1 risk\(s\): Wrong refund amount \(high impact\).*1 high-impact risk without a mitigation/s);
   const rankingHeaders=await page.locator('#owgPipelineRankingTable thead th').allTextContents();
   for(const h of ['Weighted hours (calculated)','Cost, value and payback (calculated)','Your assumptions','Observed evidence','Shadow evaluation','AI-authored','Unknowns'])
     assert(rankingHeaders.includes(h),'ranking column '+h);
   assert((await page.locator('#owgPipelineRankingTable tbody tr').count())>0);
   const [rankingCsv]=await Promise.all([page.waitForEvent('download'),page.locator('#owgPipelineRankingCsv').click()]);
   assert.equal(rankingCsv.suggestedFilename(),'implementation-ranking.csv');
   assert.match(await fs.readFile(await rankingCsv.path(),'utf8'),/^rank,idea_id,title,state,team,owner,calculated_priority_hours_ease_weighted,/);
   await page.locator('#owgPipelineRankingOrder').selectOption('payback');
   const [byPayback]=await Promise.all([page.waitForResponse(r=>r.url().includes('/ranking?order=payback')&&r.ok()),page.locator('#owgPipelineRanking').click()]);
   assert.equal((await byPayback.json()).order,'payback');
   await page.locator('#owgPipelineRankingResult').getByText(/upper payback months, ascending/).waitFor();
   const rankingAxe=await page.evaluate(async source=>{if(!window.axe)eval(source);return window.axe.run('#owgPipelineRankingResult');},axeSource);
   assert.deepEqual(rankingAxe.violations.map(v=>v.id),[]);

   await page.setViewportSize({width:390,height:844});
   assert.equal(await page.evaluate(()=>document.body.scrollWidth>window.innerWidth),false,'no horizontal overflow at phone width');
   assert.deepEqual(errors,[]);
   console.log('Automation pipeline acceptance passed: idea → assessment gate → stale-edit refusal → approval → reassessment clears approval → fresh review → implemented, assessment snapshots, CSV export, filters, catalog pin → exact revision reopen → tracked project ZIP/hash/manifest and repeat export → explicit source-check download with unknown source state, digest-only history and held-response guard → exact reported-spec association with unknown outcomes → combined read-only journey with digests and missing evidence, source/report drift and deletion → changed/deleted source refusal, deletion, AI proposal upload with citation re-check, implementation ranking with CSV, WCAG and mobile.');
 }finally{
   if(browser)await browser.close();server.kill('SIGTERM');
   await Promise.race([new Promise(resolve=>server.once('exit',resolve)),new Promise(resolve=>setTimeout(resolve,5000))]);
   if(server.exitCode===null)server.kill('SIGKILL');await fs.rm(scratch,{recursive:true,force:true});
 }
})().catch(error=>{console.error(error);process.exit(1);});
