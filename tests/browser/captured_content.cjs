const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {spawn}=require('node:child_process');
const {tmpdir}=require('node:os');
const path=require('node:path');
// Real-browser acceptance: copied text and transcripts are off until acknowledged, shown as plain text, and deletable.
(async()=>{
 const scratch=await fs.mkdtemp(path.join(tmpdir(),'owg-captured-'));
 const python=process.env.OWG_BROWSER_PYTHON||'python',base='http://127.0.0.1:8787';
 const axeSource=await fs.readFile(require.resolve('axe-core/axe.min.js'),'utf8');
 const token='browser-test-token-'+process.pid+'-'+'x'.repeat(40);await fs.mkdir(path.join(scratch,'auth'),{mode:0o700});await fs.writeFile(path.join(scratch,'auth','.api_token'),token,{mode:0o600});
 const server=spawn(python,['-m','uvicorn','privacy_app:app','--app-dir','tests/browser','--host','127.0.0.1','--port','8787'],{env:{...process.env,OWG_BROWSER_TEST_DIR:scratch},stdio:['ignore','pipe','pipe']});
 let logs='',browser,spawnError;server.on('error',e=>{spawnError=e;});for(const pipe of [server.stdout,server.stderr])pipe.on('data',c=>{logs=(logs+c).slice(-8000);});
 try{
   let ready=false;for(let i=0;i<150;i++){if(spawnError)throw spawnError;if(server.exitCode!==null)throw new Error('Server exited: '+logs);
     try{await fs.access(path.join(scratch,'session.txt'));if((await fetch(base+'/')).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,200));}
   if(!ready)throw new Error('Server not ready: '+logs);
   browser=await chromium.launch({...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}),headless:true,args:['--no-sandbox']});
   const page=await browser.newPage(),errors=[],asked=[];page.on('pageerror',e=>errors.push(e.message));
   let answer=false;page.on('dialog',d=>{asked.push(d.message());return answer?d.accept():d.dismiss();});
   const session=(await fs.readFile(path.join(scratch,'session.txt'),'utf8')).trim();
   const save=(text,kind='clipboard')=>fetch(base+'/v1/captured-content',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify({kind,text,started_at:new Date().toISOString(),source_app:'Notes',source_title:'Launch plan'})});
   const policy=()=>page.evaluate(async()=>(await (await fetch('/v1/captured-content/policy')).json()));
   await page.goto(base+'/#session='+session);await page.locator('#tab-privacy').click();
   const card=page.locator('#pvCaptured'),copies=card.getByRole('switch',{name:'Save text I copy'}),ai=card.getByRole('switch',{name:/read saved copied text/});
   await card.scrollIntoViewIfNeeded();await page.waitForFunction(()=>!document.querySelector('#pvCaptured [data-captured-switch=enabled]').disabled);
   for(const s of await card.getByRole('switch').all())assert.equal(await s.getAttribute('aria-checked'),'false');
   assert(await ai.isDisabled());assert.equal((await save('too early')).status,403);
   await copies.click();assert.match(asked.pop(),/other people's messages/);assert.equal((await policy()).clipboard.enabled,false,'declined means off');
   answer=true;await copies.click();await card.getByText(/On\. 0 saved/).waitFor();
   let now=await policy();assert.equal(now.clipboard.enabled,true);assert.equal(now.clipboard.ai_read_enabled,false);assert.equal(now.transcript.enabled,false);
   assert((await page.locator('#pvCapturedKey').textContent()).length>20,'how the key is protected is shown');
   assert.equal((await save('<img src=x onerror="window.hacked=1"> green room')).status,201);assert.equal((await save('second copy')).status,201);
   await page.evaluate(()=>window.refreshPrivacyTab());await card.getByText(/On\. 2 saved/).waitFor();
   await page.locator('#pvCapturedShow').click();await card.getByText('second copy').waitFor();
   await card.getByText('<img src=x onerror="window.hacked=1"> green room').waitFor();
   assert.equal(await page.locator('#pvCapturedItems img').count(),0);assert.equal(await page.evaluate(()=>window.hacked),undefined);
   await page.addScriptTag({content:axeSource});
   const audit=await page.evaluate(async()=>window.axe.run(document.querySelector('#pvCaptured'),{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}}));
   assert.deepEqual(audit.violations.map(v=>v.id),[]);
   await card.getByRole('button',{name:'Delete',exact:true}).first().click();await card.getByText(/On\. 1 saved/).waitFor();
   const meeting=page.locator('#pvMeeting');assert(await meeting.isHidden(),'no meeting controls while transcripts are off');
   await card.getByRole('switch',{name:'Save meeting transcripts'}).click();await meeting.getByText(/Needs a speech model once, 486 MB|does not include speech|libportaudio2/).waitFor();
   assert.equal(await meeting.getByRole('button').textContent(),'Download speech model');asked.pop();
   assert.deepEqual((await page.evaluate(async()=>window.axe.run(document.querySelector('#pvMeeting'),{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}}))).violations.map(v=>v.id),[]);
   if(process.env.OWG_SCREENSHOT)await card.screenshot({path:process.env.OWG_SCREENSHOT});
   await ai.click();await page.waitForFunction(()=>document.querySelector('#pvCaptured [data-captured-switch=ai_read_enabled]').getAttribute('aria-checked')==='true');
   assert.match(asked.pop(),/cannot be taken back/);
   await card.getByLabel('How long to keep copied text').selectOption('1');assert.equal((await page.waitForFunction(async()=>(await (await fetch('/v1/captured-content/policy')).json()).clipboard.retention_hours===1)) && true,true);
   await copies.click();await page.waitForFunction(()=>document.querySelector('#pvCaptured [data-captured-switch=enabled]').getAttribute('aria-checked')==='false');
   now=await policy();assert.deepEqual([now.counts.clipboard,now.clipboard.ai_read_enabled,now.clipboard.acknowledged],[0,false,false],'off deletes and forgets the choices');
   await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));
   assert.deepEqual(errors,[]);
   console.log('Captured-content Privacy acceptance passed: off by default, acknowledgement, plain-text display, delete one, AI reading separate, off deletes, WCAG audit, mobile width.');
 }finally{if(browser)await browser.close();server.kill('SIGTERM');await Promise.race([new Promise(r=>server.once('exit',r)),new Promise(r=>setTimeout(r,5000))]);if(server.exitCode===null)server.kill('SIGKILL');await fs.rm(scratch,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exit(1);});
