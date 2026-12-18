const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {spawn}=require('node:child_process');
const {tmpdir}=require('node:os');
const path=require('node:path');
// Real-browser acceptance: a fresh install keeps AI access OFF, refuses a connected
// agent, and only the person's own switch in the dashboard turns it on.
(async()=>{
 const scratch=await fs.mkdtemp(path.join(tmpdir(),'owg-ai-access-'));
 const python=process.env.OWG_BROWSER_PYTHON||'python',base='http://127.0.0.1:8787';
 const server=spawn(python,['-m','uvicorn','ai_access_default_app:app','--app-dir','tests/browser','--host','127.0.0.1','--port','8787'],{
   env:{...process.env,OWG_BROWSER_TEST_DIR:scratch},stdio:['ignore','pipe','pipe']});
 let logs='',browser,spawnError;
 server.on('error',error=>{spawnError=error;});for(const pipe of [server.stdout,server.stderr])pipe.on('data',chunk=>{logs=(logs+chunk).slice(-8000);});
 try{
   let ready=false;for(let i=0;i<100;i++){
     if(spawnError)throw spawnError;if(server.exitCode!==null)throw new Error('Server exited: '+logs);
     try{await fs.access(path.join(scratch,'token.txt'));if((await fetch(base+'/')).ok){ready=true;break;}}catch{}
     await new Promise(resolve=>setTimeout(resolve,200));
   }if(!ready)throw new Error('Server not ready: '+logs);
   const token=(await fs.readFile(path.join(scratch,'token.txt'),'utf8')).trim(),auth={Authorization:'Bearer '+token};
   // Before anyone touches a switch, a connected agent is refused.
   assert.equal((await fetch(base+'/v1/process-intelligence/logs',{headers:auth})).status,403);
   browser=await chromium.launch({...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}),headless:true,args:['--no-sandbox']});
   const page=await (await browser.newContext()).newPage(),errors=[];page.on('pageerror',error=>errors.push(error.message));
   const session=(await fs.readFile(path.join(scratch,'session.txt'),'utf8')).trim();
   await page.goto(base+'/#session='+session);await page.locator('[role=tab][data-tab=connect]').click();
   const master=page.locator('#owgMaster');
   await master.filter({hasText:'AI access: OFF'}).waitFor();
   const toggle=page.locator('#owgMasterSwitch');
   assert.equal(await toggle.getAttribute('aria-checked'),'false');
   await page.locator('#owgAccessSummary').filter({hasText:'nothing right now'}).waitFor();
   // The person turns it on; the same agent request now succeeds.
   await toggle.click();
   await master.filter({hasText:'AI access: ON'}).waitFor();
   assert.equal(await page.locator('#owgMasterSwitch').getAttribute('aria-checked'),'true');
   assert.equal((await fetch(base+'/v1/process-intelligence/logs',{headers:auth})).status,200);
   // And off again from the same switch.
   await page.locator('#owgMasterSwitch').click();
   await master.filter({hasText:'AI access: OFF'}).waitFor();
   assert.equal((await fetch(base+'/v1/process-intelligence/logs',{headers:auth})).status,403);
   assert.deepEqual(errors,[]);
   console.log('AI access default browser acceptance passed: OFF on a fresh install, agent refused, the person switches it on and off.');
 }finally{if(browser)await browser.close();server.kill();}
})().catch(error=>{console.error(error);process.exit(1);});
