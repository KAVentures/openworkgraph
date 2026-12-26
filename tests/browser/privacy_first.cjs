const {chromium}=require('playwright');
const assert=require('node:assert/strict'),fs=require('node:fs/promises');
const {spawn}=require('node:child_process'),{tmpdir}=require('node:os'),path=require('node:path');
// Real-browser acceptance: an administrator turns on Privacy-first mode, and an employee sees what it turned off.
(async()=>{
 const scratch=await fs.mkdtemp(path.join(tmpdir(),'owg-privacy-first-')),python=process.env.OWG_BROWSER_PYTHON||'python';
 const admin='http://127.0.0.1:8791',local='http://127.0.0.1:8787',token='admin-'+'x'.repeat(40);
 const axeSource=await fs.readFile(require.resolve('axe-core/axe.min.js'),'utf8');
 await fs.mkdir(path.join(scratch,'auth'),{mode:0o700});await fs.writeFile(path.join(scratch,'auth','.api_token'),'browser-test-token-'+'x'.repeat(40),{mode:0o600});
 const configFile=path.join(scratch,'config.json');await fs.writeFile(configFile,'{}');
 let logs='',browser;const start=(app,port)=>{const p=spawn(python,['-m','uvicorn',app+':app','--app-dir','tests/browser','--host','127.0.0.1','--port',port],{env:{...process.env,OWG_BROWSER_TEST_DIR:scratch,WORKFLOW_OBSERVER_CONFIG:configFile},stdio:['ignore','pipe','pipe']});
  p.on('error',e=>{logs+=e;});for(const pipe of [p.stdout,p.stderr])pipe.on('data',c=>{logs=(logs+c).slice(-8000);});return p;};
 const servers=[start('fleet_status_app','8791'),start('privacy_app','8787')];
 const shot=async(where,name)=>{if(process.env.OWG_SCREENSHOT)await where.screenshot({path:process.env.OWG_SCREENSHOT+name+'.png'});};
 try{
  let ready=false;for(let i=0;i<150&&!ready;i++){assert(servers.every(p=>p.exitCode===null),'Server exited: '+logs);
   try{await fs.access(path.join(scratch,'session.txt'));ready=(await fetch(admin+'/health')).ok&&(await fetch(local+'/')).ok;}catch{}if(!ready)await new Promise(r=>setTimeout(r,200));}
  assert(ready,'Servers not ready: '+logs);
  const headers={Authorization:'Bearer '+token,'Content-Type':'application/json'},policy=async()=>(await (await fetch(admin+'/v1/admin/policy/acme',{headers})).json()).policy;
  await fetch(admin+'/v1/admin/auth/bootstrap',{method:'POST',headers,body:JSON.stringify({bootstrap_token:token,email:'owner@acme.se',display_name:'Owner'})});
  browser=await chromium.launch({...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}),headless:true,args:['--no-sandbox']});
  const page=await browser.newPage({deviceScaleFactor:process.env.OWG_SCREENSHOT?2:1,bypassCSP:true}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  const audit=async where=>{await page.addScriptTag({content:axeSource});assert.deepEqual((await page.evaluate(async selector=>window.axe.run(document.querySelector(selector),{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}}),where)).violations.map(v=>[v.id,v.nodes[0].html]),[]);};
  await page.goto(admin+'/admin');await page.locator('#orgIn').fill('acme');await page.locator('#tokenBox summary').click();await page.locator('#tokenIn').fill(token);await page.locator('#tokenSignIn').click();
  await page.locator('nav button[data-tab=policy]').click();await page.getByText('Privacy-first mode is off.').waitFor();
  const before=await policy();await page.getByLabel('Permit employees to share AI-agent activity').check();
  await page.getByRole('button',{name:'Fill in Privacy-first settings'}).click();
  await page.getByText('Nothing changes until you choose Save policy.').waitFor();assert.deepEqual(await policy(),before,'only filled in');
  assert.equal(await page.getByLabel('The most an employee can choose').inputValue(),'standard');
  await audit('#policy');await shot(page.locator('#policy'),'6');
  await page.getByRole('button',{name:'Save policy'}).click();await page.getByText('Privacy-first mode is on.').waitFor();
  const saved=await policy();assert.equal(saved.recording_max_level,'standard');assert.equal(saved.recording_block_sound,true);assert.equal(saved.recording_max_days,7);assert.equal(saved.share_window_titles,false);assert.equal(saved.aggregate_min_contributors,5);assert.equal(saved.allow_agent_events,true,'other choices stay');
  await page.getByLabel('The most an employee can choose').selectOption('detailed');await page.getByRole('button',{name:'Save policy'}).click();await page.getByText('Privacy-first mode is off.').waitFor();
  // The same limits on an employee's computer.
  const limits=Object.fromEntries(Object.entries(saved).filter(([key])=>key.startsWith('recording_')));
  await fs.writeFile(configFile,JSON.stringify({organization_recording_limits:{...limits,recording_max_level:'detailed'}}));
  await page.goto(local+'/#session='+(await fs.readFile(path.join(scratch,'session.txt'),'utf8')).trim());await page.locator('#tab-privacy').click();
  const card=page.locator('#pvLevel'),off='Your organization has turned this off.';
  await card.getByText(/Your organization limits what this computer records\. The most you can choose is Detailed\./).waitFor();await card.getByText(/never turn recording on or see more/).waitFor();
  assert(await card.getByRole('radio',{name:/^Everything/}).isDisabled());assert(await card.getByRole('radio',{name:/^Detailed/}).isEnabled());
  assert(await card.getByRole('switch',{name:'Keep recording my screens'}).isDisabled());assert(await card.getByRole('switch',{name:'Keep listening'}).isDisabled());await card.getByText(off).first().waitFor();
  assert(await page.getByRole('switch',{name:'Full screen capture'}).isDisabled());assert(await page.locator('#pvCaptured').getByRole('switch',{name:'Save text I copy'}).isDisabled());
  await card.getByRole('radio',{name:/^Standard/}).focus();for(let i=0;i<3;i++)await page.keyboard.press('ArrowRight');assert.equal(await page.evaluate(()=>document.activeElement.dataset.level),'detailed','arrow keys skip what is turned off');
  await page.keyboard.press('Enter');await page.locator('#lvAsk').getByRole('button',{name:'Turn on Detailed'}).click();await page.waitForFunction(()=>document.querySelector('#pvLevel [data-level=detailed]').getAttribute('aria-checked')==='true');
  await audit('#pvLevel');await shot(card,'7');
  assert.deepEqual(errors,[]);
  console.log('Privacy-first acceptance passed: filled in before saving, other choices kept, on and off shown, limits visible to the employee, keyboard, WCAG audit.');
 }finally{await browser?.close();for(const p of servers)p.kill();await fs.rm(scratch,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
