/* Real dashboard session: score a reviewed-pairs packet on the scorecard page with its CSP enforced. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {spawn,spawnSync}=require('node:child_process');
const {tmpdir}=require('node:os');
const path=require('node:path');
(async()=>{
  const scratch=await fs.mkdtemp(path.join(tmpdir(),'owg-human-agent-scorecard-'));
  const base='http://127.0.0.1:8787',python=process.env.OWG_BROWSER_PYTHON||'python';
  const fixture=spawnSync(python,['-c','import json,sys;sys.path[:0]=["tests","."];from test_human_agent_scorecard import fixture;print(json.dumps(fixture()))'],{encoding:'utf8'});
  assert.equal(fixture.status,0,fixture.stderr);
  const packet=JSON.parse(fixture.stdout),packetPath=path.join(scratch,'reviewed-pairs.json');
  await fs.writeFile(packetPath,JSON.stringify(packet));
  const invalid=structuredClone(packet);invalid.reviewed_runs[0].reviewer_ref=invalid.reviewed_runs[0].executor_ref;
  const invalidPath=path.join(scratch,'invalid-pairs.json');await fs.writeFile(invalidPath,JSON.stringify(invalid));
  const server=spawn(python,['-m','uvicorn','process_logs_app:app','--app-dir','tests/browser','--host','127.0.0.1','--port','8787'],
    {env:{...process.env,OWG_BROWSER_TEST_DIR:scratch},stdio:['ignore','pipe','pipe']});
  let logs='',browser,spawnError;server.on('error',e=>{spawnError=e;});
  for(const pipe of [server.stdout,server.stderr])pipe.on('data',c=>{logs=(logs+c).slice(-8000);});
  try{
    let ready=false;
    for(let i=0;i<150;i++){if(spawnError)throw spawnError;if(server.exitCode!==null)throw Error(logs);
      try{await fs.access(path.join(scratch,'session.txt'));if((await fetch(base+'/')).ok){ready=true;break;}}catch{}
      await new Promise(r=>setTimeout(r,200));}
    assert.ok(ready,logs);
    browser=await chromium.launch({...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}),headless:true,args:['--no-sandbox']});
    const context=await browser.newContext(),page=await context.newPage(),errors=[],foreign=[],posts=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('console',m=>{if(m.type()==='error'&&/Content Security Policy/.test(m.text()))errors.push(m.text());});
    page.on('request',r=>{if(new URL(r.url()).origin!==base)foreign.push(r.url());if(r.method()==='POST')posts.push(new URL(r.url()).pathname);});
    const session=(await fs.readFile(path.join(scratch,'session.txt'),'utf8')).trim();
    await page.goto(base+'/#session='+encodeURIComponent(session));
    await page.locator('a[href="/human-agent-scorecard"]').waitFor({state:'attached'});
    await page.locator('[role=tab][data-tab=export]').click();
    // A slow computer shows the page before its script runs. A file chosen by then must not be missed.
    let runScript;const chosen=new Promise(r=>{runScript=r;});
    await page.route('**/scorecard-packet.js',async route=>{await chosen;await route.continue();});
    await page.locator('a[href="/human-agent-scorecard"]').click();
    await page.getByRole('heading',{name:'Human and agent scorecard'}).waitFor();
    assert.ok(await page.locator('#score').isDisabled());

    await page.locator('#packet').setInputFiles(invalidPath);runScript();
    await page.locator('#status').filter({hasText:'Nothing has been sent yet.'}).waitFor();
    assert.deepEqual(posts,[]);
    await page.locator('#score').click();
    await page.locator('#status').filter({hasText:'reviewer must be distinct from declared executor'}).waitFor();
    assert.ok(await page.locator('#report').isHidden());

    await page.locator('#packet').setInputFiles(packetPath);
    await page.locator('#status').filter({hasText:'Nothing has been sent yet.'}).waitFor();
    await page.locator('#score').click();
    await page.locator('#status').filter({hasText:'Scored 3 enrolled cases.'}).waitFor();
    const arms=await page.locator('#arms').innerText();
    assert.match(arms,/Missing runs\s+1\s+1/);
    assert.match(arms,/Safe successes \(success, no consequential error\)\s+2\s+1/);
    assert.match(await page.locator('#pairs').innerText(),/Complete pairs\s+2/);
    assert.match(await page.locator('#comparisons').innerText(),/Elapsed time \(ms\)\s+2\s+0\s+100\s+60\s+-40/);
    assert.match(await page.locator('#limitations').innerText(),/not an employee ranking/i);
    const pageText=await page.locator('main').innerText();
    for(const row of packet.reviewed_runs)for(const key of ['case_ref','run_ref','reviewer_ref','executor_ref'])assert.ok(!pageText.includes(row[key]),key);

    const [download]=await Promise.all([page.waitForEvent('download'),page.locator('#download').click()]);
    const report=JSON.parse(await fs.readFile(await download.path(),'utf8'));
    assert.equal(report.format,'owg.human-agent-scorecard.v1');assert.equal(report.deployment_authorized,false);
    await page.locator('#clear').click();
    assert.ok(await page.locator('#report').isHidden());assert.ok(await page.locator('#score').isDisabled());

    assert.equal(await page.locator('#arms tr, #pairs tr, #comparisons table, #limitations li').count(),0);
    await page.setViewportSize({width:375,height:800});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),'no horizontal page scroll at phone width');
    assert.deepEqual(posts,['/v1/evaluations/human-agent-scorecard','/v1/evaluations/human-agent-scorecard']);
    assert.deepEqual(foreign,[]);assert.deepEqual(errors,[]);
    console.log('human agent scorecard browser test passed');
  }finally{
    if(browser)await browser.close();
    server.kill();await fs.rm(scratch,{recursive:true,force:true});
  }
})().catch(e=>{console.error(e);process.exit(1);});
