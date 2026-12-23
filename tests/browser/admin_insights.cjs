const {chromium}=require('playwright');
const assert=require('node:assert/strict'),fs=require('node:fs/promises');
const {spawn}=require('node:child_process'),{tmpdir}=require('node:os'),path=require('node:path');
// Admin insights show evidence coverage beside patterns: org-wide and per team, thresholded by the gateway.
(async()=>{
 const scratch=await fs.mkdtemp(path.join(tmpdir(),'owg-insights-browser-'));
 const base='http://127.0.0.1:8792',token='admin-'+'x'.repeat(40);
 const python=process.env.OWG_BROWSER_PYTHON||'python';
 const server=spawn(python,['-m','uvicorn','fleet_status_app:app','--app-dir','tests/browser','--host','127.0.0.1','--port','8792'],{
  env:{...process.env,OWG_BROWSER_TEST_DIR:scratch},stdio:['ignore','pipe','pipe']});
 let logs='',browser,spawnError;
 server.on('error',e=>spawnError=e);for(const stream of [server.stdout,server.stderr])stream.on('data',chunk=>logs=(logs+chunk).slice(-8000));
 try{
  let ready=false;for(let i=0;i<100;i++){
   if(spawnError)throw spawnError;if(server.exitCode!==null)throw new Error('Owned Gateway exited: '+logs);
   try{if((await fetch(base+'/health')).ok){ready=true;break;}}catch{}
   await new Promise(resolve=>setTimeout(resolve,200));
  }assert(ready,'Owned Gateway not ready: '+logs);
  const r=await fetch(base+'/v1/admin/auth/bootstrap',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
   body:JSON.stringify({bootstrap_token:token,email:'owner@acme.se',display_name:'Owned admin'})});
  assert(r.ok,await r.text());
  browser=await chromium.launch({...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE}:{}),headless:true,args:['--no-sandbox']});
  const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(base+'/admin');
  await page.locator('#orgIn').fill('acme');await page.locator('#tokenBox summary').click();await page.locator('#tokenIn').fill(token);
  await page.locator('#tokenSignIn').click();
  await page.locator('#stats').waitFor();
  await page.locator('nav button[data-tab=insights]').click();
  await page.locator('#insightReload').click();
  // No evidence yet: coverage says so, naming the default minimum of 5, without an exact count below the minimum.
  await page.locator('#insightSummary').filter({hasText:'Evidence from fewer than 5 reported identities'}).waitFor();
  await page.locator('#teamInsightSummary').filter({hasText:/team/i}).waitFor();
  assert.doesNotMatch(await page.locator('#teamInsightSummary').textContent(),/unavailable/);
  assert.equal(await page.locator('#teamInsightCards .card').count(),0);
  assert.deepEqual(errors,[]);
  console.log('Admin insights browser acceptance passed: org and team coverage render from the gateway without exact small counts.');
 }finally{
  if(browser)await browser.close();server.kill('SIGTERM');
  await Promise.race([new Promise(resolve=>server.once('exit',resolve)),new Promise(resolve=>setTimeout(resolve,5000))]);
  if(server.exitCode===null)server.kill('SIGKILL');await fs.rm(scratch,{recursive:true,force:true});
 }
})().catch(error=>{console.error(error);process.exit(1);});
