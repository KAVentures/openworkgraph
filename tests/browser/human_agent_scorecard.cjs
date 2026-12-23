const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {spawn}=require('node:child_process');
const {tmpdir}=require('node:os');
const path=require('node:path');
(async()=>{
 const scratch=await fs.mkdtemp(path.join(tmpdir(),'owg-paired-scorecard-'));
 const python=process.env.OWG_BROWSER_PYTHON||'python',base='http://127.0.0.1:8787';
 const server=spawn(python,['-m','uvicorn','process_logs_app:app','--app-dir','tests/browser','--host','127.0.0.1','--port','8787'],{env:{...process.env,OWG_BROWSER_TEST_DIR:scratch},stdio:['ignore','pipe','pipe']});
 let logs='',browser,spawnError;server.on('error',e=>spawnError=e);
 for(const stream of [server.stdout,server.stderr])stream.on('data',c=>{logs=(logs+c).slice(-8000);});
 try{
  let ready=false;for(let i=0;i<100;i++){if(spawnError)throw spawnError;if(server.exitCode!==null)throw Error(logs);try{await fs.access(path.join(scratch,'session.txt'));if((await fetch(base+'/')).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,200));}
  assert.ok(ready,logs);
  browser=await chromium.launch({...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}),headless:true,args:['--no-sandbox']});
  const page=await browser.newPage({acceptDownloads:true}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(base+'/#session='+(await fs.readFile(path.join(scratch,'session.txt'),'utf8')).trim());
  await page.locator('[role=tab][data-tab=export]').click();
  const card=page.locator('#owgHumanAgentScorecard');
  const input=card.getByLabel('Open aggregate scorecard JSON');
  await input.waitFor({timeout:8000});
  const generated=require('node:child_process').execFileSync(python,['-c',`
import json, runpy
from evals.human_agent_scorecard import scorecard
packet = runpy.run_path("tests/test_human_agent_scorecard.py")["fixture"]()
full = scorecard(packet)
packet["reviewed_runs"] = []
print(json.dumps([full, scorecard(packet), packet]))
`],{encoding:'utf8'});
  const [full,empty,privatePacket]=JSON.parse(generated);
  const sent=[];
  page.on('request',req=>{if(req.postData()?.includes('owg.human-agent-'))sent.push(req.url());});
  const open=async data=>input.setInputFiles({name:'review.json',mimeType:'application/json',
    buffer:Buffer.from(JSON.stringify(data))});
  const status=card.getByRole('status');
  await open(full);
  await status.filter({hasText:'loaded'}).waitFor();
  assert.equal(await card.locator('table').count(),3);
  assert.match(await card.innerText(),/3 enrolled cases · 2 reviewed pairs · 1 with two safe successes/);
  const all=card.getByRole('table',{name:'All reviewed pairs'});
  assert.deepEqual(await all.locator('tbody tr').first().locator('td').allTextContents(),['2','0','100','60','-40']);
  assert.deepEqual(await all.locator('tbody tr').nth(1).locator('td').allTextContents(),['1','1','0','0','0']);
  await card.getByRole('button',{name:'Clear scorecard'}).click();
  assert.equal(await card.locator('table').count(),0);
  await open(empty);
  await status.filter({hasText:'loaded'}).waitFor();
  assert.deepEqual(await all.locator('tbody tr').first().locator('td').allTextContents(),
    ['0','0','Unknown','Unknown','Unknown']);
  for(const invalid of [privatePacket,{...full,deployment_authorized:true},
    {...full,complete_pairs:10},{...full,missing_pair_slots:0},'x'.repeat(32769)]){
    await open(invalid);
    await status.filter({hasText:'Choose a valid'}).waitFor();
    assert.equal(await card.locator('table').count(),0);
  }
  assert.deepEqual(sent,[]);
  assert.deepEqual(errors,[]);
  console.log('PASS paired scorer output, missingness, local clear and rejected packets');
 }finally{if(browser)await browser.close();server.kill();}
})().catch(error=>{console.error(error);process.exit(1);});
