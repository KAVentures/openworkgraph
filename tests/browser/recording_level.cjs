const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const {spawn}=require('node:child_process');
const {tmpdir}=require('node:os');
const path=require('node:path');
// Real-browser acceptance: one choice of how much is recorded, one clear question before more, and nothing by accident.
(async()=>{
 const scratch=await fs.mkdtemp(path.join(tmpdir(),'owg-level-'));
 const python=process.env.OWG_BROWSER_PYTHON||'python',base='http://127.0.0.1:8787';
 const axeSource=await fs.readFile(require.resolve('axe-core/axe.min.js'),'utf8');
 const token='browser-test-token-'+process.pid+'-'+'x'.repeat(40);await fs.mkdir(path.join(scratch,'auth'),{mode:0o700});await fs.writeFile(path.join(scratch,'auth','.api_token'),token,{mode:0o600});
 await fs.writeFile(path.join(scratch,'config.json'),'{}');
 const server=spawn(python,['-m','uvicorn','privacy_app:app','--app-dir','tests/browser','--host','127.0.0.1','--port','8787'],{env:{...process.env,OWG_BROWSER_TEST_DIR:scratch},stdio:['ignore','pipe','pipe']});
 let logs='',browser,spawnError;server.on('error',e=>{spawnError=e;});for(const pipe of [server.stdout,server.stderr])pipe.on('data',c=>{logs=(logs+c).slice(-8000);});
 try{
   let ready=false;for(let i=0;i<150;i++){if(spawnError)throw spawnError;if(server.exitCode!==null)throw new Error('Server exited: '+logs);
     try{await fs.access(path.join(scratch,'session.txt'));if((await fetch(base+'/')).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,200));}
   if(!ready)throw new Error('Server not ready: '+logs);
   browser=await chromium.launch({...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}),headless:true,args:['--no-sandbox']});
   const page=await browser.newPage({deviceScaleFactor:process.env.OWG_SCREENSHOT?2:1}),errors=[];page.on('pageerror',e=>errors.push(e.message));
   const session=(await fs.readFile(path.join(scratch,'session.txt'),'utf8')).trim();
   const current=()=>page.evaluate(async()=>(await (await fetch('/v1/recording-level')).json()));
   const shot=async(where,name)=>{if(process.env.OWG_SCREENSHOT)await where.screenshot({path:process.env.OWG_SCREENSHOT+name+'.png'});};
   assert.equal((await fetch(base+'/v1/recording-level',{method:'PUT',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify({level:'everything',acknowledged:true})})).status,403,'an AI app cannot choose');
   await page.goto(base+'/#session='+session);await page.locator('#tab-privacy').click();
   const card=page.locator('#pvLevel'),ask=page.locator('#lvAsk'),level=name=>card.getByRole('radio',{name:new RegExp('^'+name)});
   const chosen=name=>page.waitForFunction(value=>document.querySelector(`#pvLevel [data-level=${value}]`)?.getAttribute('aria-checked')==='true',name);
   await chosen('standard');
   const screen=card.getByRole('switch',{name:'Keep recording my screens'}),listen=card.getByRole('switch',{name:'Keep listening'});
   assert(await screen.isDisabled(),'pictures come first');assert.equal(await listen.getAttribute('aria-checked'),'false');
   await page.addScriptTag({content:axeSource});
   const audit=async where=>assert.deepEqual((await page.evaluate(async selector=>window.axe.run(document.querySelector(selector),{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}}),where)).violations.map(v=>v.id),[]);
   await audit('#pvLevel');await shot(card,'1');
   await level('Everything').click();await ask.getByText(/password or key/).waitFor();
   assert.equal(await ask.getByRole('checkbox').isChecked(),false,'AI reading is not chosen for them');
   await audit('#lvAsk');await shot(ask,'2');
   await page.keyboard.press('Escape');await ask.waitFor({state:'hidden'});assert.equal((await current()).level,'standard','closing means no');
   await level('Detailed').click();await ask.getByRole('button',{name:'Turn on Detailed'}).click();await chosen('detailed');
   await card.getByRole('button',{name:'Choose apps'}).waitFor();
   await level('Detailed').focus();await page.keyboard.press('ArrowRight');assert.equal((await current()).level,'detailed','arrow keys only move');
   await page.keyboard.press('Enter');await ask.getByRole('button',{name:'Turn on Everything'}).click();await chosen('everything');
   let now=await current();assert(Object.values(now.parts).every(Boolean));assert.equal(now.always_sound,false);assert.equal(now.always_screen,false);
   const policy=await page.evaluate(async()=>(await (await fetch('/v1/captured-content/policy')).json()));assert.equal(policy.clipboard.ai_read_enabled,false);
   await screen.click();await ask.getByRole('button',{name:'Keep recording'}).click();await page.waitForFunction(()=>document.querySelector('#lvScreen').getAttribute('aria-checked')==='true');
   await listen.click();await ask.getByText(/I will tell them/).waitFor();await shot(ask,'3');await ask.getByRole('button',{name:'Keep listening'}).click();
   await page.waitForFunction(()=>document.querySelector('#lvSound').getAttribute('aria-checked')==='true');
   await card.getByText(/Needed once, 486 MB|not available for this computer|libportaudio2/).waitFor();
   await card.getByLabel('What to listen to').selectOption('microphone');await page.waitForFunction(async()=>(await (await fetch('/v1/recording-level')).json()).listen_to==='microphone');
   await card.getByLabel('Space for pictures').selectOption('25');await page.waitForFunction(async()=>(await (await fetch('/v1/recording-level')).json()).pictures.max_gb===25);
   await page.waitForFunction(()=>document.querySelector('#lvSpaceText').textContent.includes('of 25 GB'));
   // Two changes right after each other, while the page is still loading the first: both count and both are shown.
   await page.route('**/v1/history-policy',async route=>{await new Promise(r=>setTimeout(r,1200));await route.continue();});
   await card.getByLabel('Space for pictures').selectOption('50');await page.waitForFunction(async()=>(await (await fetch('/v1/recording-level')).json()).pictures.max_gb===50);
   await page.waitForTimeout(300);await card.getByLabel('Space for pictures').selectOption('100');await card.getByLabel('What to listen to').selectOption('computer');
   await page.waitForFunction(()=>document.querySelector('#lvSpaceText').textContent.includes('of 100 GB')&&document.querySelector('#lvSource').value==='computer');
   now=await current();assert.equal(now.pictures.max_gb,100);assert.equal(now.listen_to,'computer');await page.unrouteAll({behavior:'wait'});
   await audit('#pvLevel');await shot(card,'4');
   const copied=page.locator('#pvCaptured').getByRole('switch',{name:'Save text I copy'});page.once('dialog',d=>d.accept());await copied.click();
   await card.getByText(/Your own mix/).waitFor();assert.equal(await card.locator('[aria-checked=true][role=radio]').count(),0);
   await level('Standard').click();await ask.getByRole('button',{name:'Go back to Standard'}).click();await chosen('standard');
   now=await current();assert.equal(Object.values(now.parts).some(Boolean),false);assert.equal(now.always_screen,false);assert.equal(now.always_sound,true,'listening is its own choice');
   await listen.click();await ask.getByRole('button',{name:'Stop listening'}).click();await page.waitForFunction(()=>document.querySelector('#lvSound').getAttribute('aria-checked')==='false');
   await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));await shot(card,'5');
   assert.deepEqual(errors,[]);
   console.log('Recording-level acceptance passed: standard by default, one question each, no by closing, extras separate, own mix, back to standard, keyboard, WCAG audit, mobile width.');
 }finally{if(browser)await browser.close();server.kill('SIGTERM');await Promise.race([new Promise(r=>server.once('exit',r)),new Promise(r=>setTimeout(r,5000))]);if(server.exitCode===null)server.kill('SIGKILL');await fs.rm(scratch,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exit(1);});
