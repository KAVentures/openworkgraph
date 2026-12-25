const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {spawn}=require('node:child_process');
const {tmpdir}=require('node:os');
const path=require('node:path');
// Real-browser acceptance: a no leaves everything off and easy to turn on; one yes connects the ticked app only.
(async()=>{
 const scratch=await fs.mkdtemp(path.join(tmpdir(),'owg-ai-setup-')),home=path.join(scratch,'home');
 for(const folder of ['.cursor','.gemini'])await fs.mkdir(path.join(home,folder),{recursive:true});
 const python=process.env.OWG_BROWSER_PYTHON||'python',base='http://127.0.0.1:8787';
 const server=spawn(python,['-m','uvicorn','ai_access_default_app:app','--app-dir','tests/browser','--host','127.0.0.1','--port','8787'],{
   env:{...process.env,OWG_BROWSER_TEST_DIR:scratch,OWG_CONNECTIONS_HOME:home},stdio:['ignore','pipe','pipe']});
 let logs='',browser,spawnError;
 server.on('error',error=>{spawnError=error;});for(const pipe of [server.stdout,server.stderr])pipe.on('data',chunk=>{logs=(logs+chunk).slice(-8000);});
 try{
   let ready=false;for(let i=0;i<100;i++){
     if(spawnError)throw spawnError;if(server.exitCode!==null)throw new Error('Server exited: '+logs);
     try{await fs.access(path.join(scratch,'token.txt'));if((await fetch(base+'/')).ok){ready=true;break;}}catch{}
     await new Promise(resolve=>setTimeout(resolve,200));
   }if(!ready)throw new Error('Server not ready: '+logs);
   const auth={Authorization:'Bearer '+(await fs.readFile(path.join(scratch,'token.txt'),'utf8')).trim()};
   const agent=async()=>(await fetch(base+'/v1/process-intelligence/logs',{headers:auth})).status;
   browser=await chromium.launch({...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}),headless:true,args:['--no-sandbox']});
   const page=await (await browser.newContext()).newPage(),errors=[];page.on('pageerror',error=>errors.push(error.message));
   await page.goto(base+'/#session='+(await fs.readFile(path.join(scratch,'session.txt'),'utf8')).trim());
   const card=page.locator('#aiSetup'),chip=page.locator('#aiStatusChip'),click=name=>card.getByRole('button',{name,exact:true}).click();
   await card.getByRole('heading',{name:'Let your AI learn how you work?'}).waitFor();
   const checkAxe=async()=>{
     await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
     const found=await page.evaluate(()=>window.axe.run('#aiSetup',{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}}));
     assert.deepEqual(found.violations.map(v=>v.id),[]);
   };
   await checkAxe();
   // No: nothing changes, and it stays easy to find, also from another page.
   await click('No');
   await card.filter({hasText:"Your AI apps can't use your work yet."}).waitFor();
   assert.equal(await agent(),403);
   await checkAxe();
   await page.locator('#tab-privacy').click();
   await chip.filter({hasText:'Turn on AI'}).click();
   // Yes, for one of the two apps.
   await card.getByLabel('Gemini CLI').uncheck();
   await click('Yes, set it up');
   await card.getByRole('heading',{name:'Done'}).waitFor();
   await checkAxe();
   assert.equal(await agent(),200);
   assert.ok(JSON.parse(await fs.readFile(path.join(home,'.cursor','mcp.json'),'utf8')).mcpServers.openworkgraph);
   await assert.rejects(fs.access(path.join(home,'.gemini','settings.json')));
   await click('OK');await card.waitFor({state:'hidden'});
   await chip.filter({hasText:'AI access: on'}).waitFor();
   // Switched off later: the page notices and offers it again.
   await page.locator('#tab-privacy').click();await page.locator('#pvAiSwitch').click();
   await page.locator('#tab-overview').click();
   await card.filter({hasText:"Cursor can't use your work, because AI access is off."}).waitFor();
   await click('Turn on AI');
   assert.equal(await card.getByLabel('Gemini CLI').isChecked(),false);
   assert.deepEqual(errors,[]);
   console.log('AI setup browser acceptance passed: a no is easy to undo, one yes connects only the ticked app.');
 }finally{if(browser)await browser.close();server.kill();}
})().catch(error=>{console.error(error);process.exit(1);});
