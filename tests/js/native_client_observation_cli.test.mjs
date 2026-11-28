import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {createHash} from 'node:crypto';
import {spawn,spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {createObserver} from '../../shared/native_client_observation.mjs';
import {main,strictJson} from '../../scripts/owg_native_invocation_capture.mjs';

const sha=raw=>createHash('sha256').update(raw).digest('hex');
const c=createObserver(sha);
const script=fileURLToPath(new URL('../../scripts/owg_native_invocation_capture.mjs',import.meta.url));
const p=n=>String(n).repeat(64);

function fixture(t){
  const dir=fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()),'owg-invocation-'));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  const project=path.join(dir,'project');
  const capture=path.join(dir,'capture');
  const skill=path.join(project,'.claude','skills','demo','SKILL.md');
  fs.mkdirSync(path.dirname(skill),{recursive:true});
  fs.writeFileSync(skill,'---\nname: demo\n---\nSynthetic test only.');
  const settings=path.join(project,'.claude','settings.json');
  fs.writeFileSync(settings,'{"permissions":{"deny":["Bash"]}}');
  const setupBody={
    format:'openworkgraph.native-skill-project-receipt.v1',operation:'review',
    package_sha256:p(1),packet_sha256:p(2),proposal_sha256:p(3),
    skill_relative_path:'.claude/skills/demo/SKILL.md',
    skill_sha256:sha(fs.readFileSync(skill)),exact_installed_file_checked:true,
    skill_present_after_operation:true,project_isolation_verified:false,
    client_discovery_verified:false,skill_invocation_verified:false,
    client_permissions_verified:false,deployment_verified:false,
    business_outcome_verified:false,execution_authorized:false
  };
  const setupPin=c.digest(setupBody);
  const setup=path.join(dir,'setup.json'),task=path.join(dir,'task.txt'),policy=path.join(dir,'policy.json'),output=path.join(dir,'output.txt');
  fs.writeFileSync(setup,JSON.stringify({...setupBody,receipt_sha256:setupPin},null,2));
  fs.writeFileSync(task,'/demo synthetic input');
  fs.writeFileSync(policy,'{"declared":"synthetic only"}');
  fs.writeFileSync(output,'synthetic result');
  const originals=['--setup',setup,'--task',task,'--policy',policy];
  function call(args,payload){
    let out='';
    main(args,{stdin:()=>Buffer.from(JSON.stringify(payload)),stdout:x=>{out+=x;}});
    return out?JSON.parse(out):null;
  }
  const prep=['prepare','--capture',capture,'--project',project,...originals,'--setup-pin',setupPin,'--client-version','2.1.400','--reviewed-tool','Read','--confirm-isolated'];
  function load(){
    return call(prep);
  }
  function read(name){
    return JSON.parse(fs.readFileSync(path.join(capture,name),'utf8'));
  }
  function payload(type,extra={}){
    return {hook_event_name:type,session_id:'private-session',cwd:project,permission_mode:'default',...extra};
  }
  function hookArgs(plan){
    return ['observe','--capture',capture,'--plan-pin',plan.plan_sha256];
  }
  function hook(plan,type,extra={}){
    return call(hookArgs(plan),payload(type,extra));
  }
  function finalize(plan,includeOutput=true){
    return call(['finalize','--capture',capture,'--plan-pin',plan.plan_sha256,...originals,
      ...(includeOutput?['--output',output]:[]),'--confirm-session-closed']);
  }
  function verify(plan,review,includeOutput=true){
    return call(['verify','--capture',capture,'--plan-pin',plan.plan_sha256,...originals,
      ...(includeOutput?['--output',output]:[]),'--review-pin',review.review_sha256]);
  }
  function events(){
    return fs.readdirSync(path.join(capture,'events')).map(name=>path.join(capture,'events',name));
  }
  return {dir,project,capture,skill,settings,setup,task,policy,output,prep,call,load,read,payload,hookArgs,hook,finalize,verify,events};
}

const pause=()=>new Promise(resolve=>setTimeout(resolve,8));
async function complete(f,plan){
  const sequence=[
    ['SessionStart',{source:'startup'}],
    ['UserPromptExpansion',{expansion_type:'slash_command',command_name:'demo',command_source:'projectSettings',prompt:'/demo synthetic input'}],
    ['UserPromptSubmit',{prompt:'private expanded prompt'}],
    ['PreToolUse',{tool_name:'Read',tool_use_id:'private-call',tool_input:{path:'private input'}}],
    ['PostToolUse',{tool_name:'Read',tool_use_id:'private-call',tool_response:'private result'}],
    ['Stop',{last_assistant_message:'synthetic result',stop_hook_active:false}],
    ['SessionEnd',{reason:'prompt_input_exit'}]
  ];
  for(const [kind,detail] of sequence){await pause();f.hook(plan,kind,detail);}
}

test('complete local invocation observation, exact receipt and independent recomputation',async t=>{
  const f=fixture(t),before=fs.readFileSync(f.settings),plan=f.load();
  assert.equal(plan.settings_modified,false);
  assert.deepEqual(fs.readFileSync(f.settings),before);
  const fragment=f.read('hook-fragment.json');
  assert.deepEqual(Object.keys(fragment.hooks).sort(),[...c.TYPES].sort());
  for(const groups of Object.values(fragment.hooks)){
    assert.equal(groups.length,1);
    const hook=groups[0].hooks[0];
    assert.equal(hook.type,'command');
    assert.equal(hook.command,process.execPath);
    assert.deepEqual(hook.args,[script,...f.hookArgs(plan)]);
    assert.equal(hook.onFailure,undefined);
  }
  await complete(f,plan);
  const result=f.finalize(plan);
  assert.equal(result.status,'consistent_retained_observations');
  assert.equal(result.event_count,7);
  assert.equal(result.exact_output_bytes_match_observed_stop,true);
  const receipt=f.read('review.json');
  assert.equal(receipt.skill_invocation_verified,false);
  assert.equal(receipt.business_outcome_verified,false);
  assert.equal(receipt.client_permissions_verified,false);
  assert.equal(result.invocation_artifact_file_sha256,sha(fs.readFileSync(path.join(f.capture,'review.json'))));
  assert.equal(f.verify(plan,result).exact_retained_inventory_recomputed,true);
  for(const file of [...f.events(),path.join(f.capture,'review.json'),path.join(f.capture,'plan.json')]){
    const raw=fs.readFileSync(file,'utf8');
    for(const privateText of [f.project,'private-session','private-call','private expanded prompt','private input','private result','synthetic result','synthetic input']){
      assert.equal(raw.includes(privateText),false);
    }
  }
  assert.throws(()=>f.hook(plan,'SessionEnd',{reason:'other'}));
  assert.throws(()=>f.finalize(plan));
  assert.equal(f.verify(plan,result).exact_retained_inventory_recomputed,true);
});

test('missing output and hooks are preserved rather than treated as success',t=>{
  const f=fixture(t),plan=f.load(),result=f.finalize(plan,false);
  assert.equal(result.status,'incomplete_observation');
  assert.equal(result.event_count,0);
  assert.equal(result.exact_output_bytes_match_observed_stop,false);
  assert(result.coverage_gaps.includes('exact_output_file_unavailable'));
  assert(result.coverage_gaps.includes('single_exact_project_command_expansion_not_established'));
  assert.equal(f.verify(plan,result,false).status,'incomplete_observation');
  assert.throws(()=>f.verify(plan,result,true));
});

test('prepare refuses wrong independent pins, changed installed bytes and overlapping trees',t=>{
  const f=fixture(t);
  const bad=f.prep.slice();
  bad[bad.indexOf('--setup-pin')+1]=p(0);
  assert.throws(()=>f.call(bad));
  assert.equal(fs.existsSync(f.capture),false);
  const overlap=f.prep.slice();
  overlap[overlap.indexOf('--capture')+1]=path.join(f.project,'nested-capture');
  assert.throws(()=>f.call(overlap));
  fs.appendFileSync(f.skill,'changed');
  assert.throws(()=>f.load());
  assert.equal(fs.existsSync(f.capture),false);
});

test('capture refuses malformed inputs without retaining raw payload or overriding permissions',t=>{
  const f=fixture(t),plan=f.load();
  for(const raw of [
    '{"hook_event_name":"Stop","hook_event_name":"SessionEnd"}',
    '{"a":{"x":1,"\\u0078":2}}',
    '{"session_id":"x","hook_event_name":"Unrecognized"}',
    '{"n":1e999}',
    '{"x":true} trailing'
  ]){
    assert.throws(()=>main(f.hookArgs(plan),{stdin:()=>Buffer.from(raw)}));
    assert.equal(f.events().length,0);
  }
  assert.throws(()=>main(f.hookArgs(plan),{stdin:()=>Buffer.from([0xff,0xfe])}));
  assert.equal(f.events().length,0);
  assert.equal(strictJson(Buffer.from('{"a":[1,2.5,{"b":false}]}')).a[1],2.5);
  assert.throws(()=>strictJson(Buffer.from('['.repeat(45)+'0'+']'.repeat(45))));
});

test('modified originals, event inventory and receipt refuse independent verification',async t=>{
  const f=fixture(t),plan=f.load();
  await complete(f,plan);
  const result=f.finalize(plan);
  const originalTask=fs.readFileSync(f.task);
  fs.appendFileSync(f.task,'changed');
  assert.throws(()=>f.verify(plan,result));
  fs.writeFileSync(f.task,originalTask);
  const event=f.events()[0],eventRaw=fs.readFileSync(event),altered=JSON.parse(eventRaw);
  altered.project_matches=!altered.project_matches;
  fs.writeFileSync(event,JSON.stringify(altered));
  assert.throws(()=>f.verify(plan,result));
  fs.writeFileSync(event,eventRaw);
  fs.renameSync(event,event+'.missing');
  assert.throws(()=>f.verify(plan,result));
  fs.renameSync(event+'.missing',event);
  assert.equal(f.verify(plan,result).exact_retained_inventory_recomputed,true);
  const reviewPath=path.join(f.capture,'review.json');
  const receipt=JSON.parse(fs.readFileSync(reviewPath));
  receipt.execution_authorized=true;
  fs.writeFileSync(reviewPath,JSON.stringify(receipt));
  assert.throws(()=>f.verify(plan,result));
});

test('post-session skill mutation and missing project remain explicit',async t=>{
  const f=fixture(t),plan=f.load();
  await complete(f,plan);
  fs.appendFileSync(f.skill,'changed');
  const result=f.finalize(plan);
  assert(result.observed_deviations.includes('post_session_skill_changed'));
  fs.rmSync(f.project,{recursive:true});
  assert.equal(f.verify(plan,result).exact_retained_inventory_recomputed,true);
});

test('missing project at closure does not hide an attempted observation',t=>{
  const f=fixture(t),plan=f.load();
  f.hook(plan,'SessionStart',{source:'startup'});
  fs.rmSync(f.project,{recursive:true});
  const result=f.finalize(plan,false);
  assert.equal(result.event_count,1);
  assert(result.coverage_gaps.includes('post_session_skill_unavailable'));
  assert.equal(f.verify(plan,result,false).status,'incomplete_observation');
});

test('new capture required, wrong plan refused and local settings untouched',t=>{
  const f=fixture(t),plan=f.load();
  assert.throws(()=>f.load());
  const wrong={...plan,plan_sha256:p(0)};
  assert.throws(()=>f.hook(wrong,'SessionStart',{source:'startup'}));
  assert.equal(f.events().length,0);
  assert.equal(fs.readFileSync(f.settings,'utf8'),'{"permissions":{"deny":["Bash"]}}');
});

test('real hook subprocess captures no raw stdout or permit decision',t=>{
  const f=fixture(t),plan=f.load();
  const result=spawnSync(process.execPath,[script,...f.hookArgs(plan)],{
    input:JSON.stringify(f.payload('SessionStart',{source:'startup'})),encoding:'utf8'
  });
  assert.equal(result.status,0,result.stderr);
  assert.equal(result.stdout,'');
  assert.equal(f.events().length,1);
  const failed=spawnSync(process.execPath,[script,...f.hookArgs(plan)],{
    input:'not JSON private text',encoding:'utf8'
  });
  assert.equal(failed.status,1);
  assert.equal(failed.stdout,'');
  assert(!failed.stderr.includes('private text'));
  assert.equal(f.events().length,1);
});

test('concurrent real hook subprocesses retain independent event inventory',async t=>{
  const f=fixture(t),plan=f.load();
  const runs=Array.from({length:6},(_,i)=>new Promise((resolve,reject)=>{
    const child=spawn(process.execPath,[script,...f.hookArgs(plan)],{stdio:['pipe','pipe','pipe']});
    let stdout='',stderr='';
    child.stdout.on('data',x=>{stdout+=x;});
    child.stderr.on('data',x=>{stderr+=x;});
    child.on('error',reject);
    child.on('close',status=>resolve({status,stdout,stderr}));
    child.stdin.end(JSON.stringify(f.payload('PreToolUse',{tool_name:'Read',tool_use_id:'call-'+i})));
  }));
  const results=await Promise.all(runs);
  assert(results.every(x=>x.status===0&&x.stdout===''),JSON.stringify(results));
  assert.equal(f.events().length,6);
  const receipt=f.finalize(plan,false);
  assert.equal(receipt.event_count,6);
  assert.equal(f.read('review.json').tool_call_counts.unresolved_calls,6);
});

test('symlinked installed skill rejected before any observation directory is written',{skip:process.platform==='win32'},t=>{
  const f=fixture(t);
  const outside=path.join(f.dir,'outside.md');
  fs.renameSync(f.skill,outside);
  fs.symlinkSync(outside,f.skill);
  assert.throws(()=>f.load());
  assert.equal(fs.existsSync(f.capture),false);
});

test('stale lock refuses further capture, never discards observations',t=>{
  const f=fixture(t),plan=f.load();
  f.hook(plan,'SessionStart',{source:'startup'});
  fs.mkdirSync(path.join(f.capture,'.observation-lock'));
  assert.throws(()=>f.hook(plan,'SessionEnd',{reason:'other'}),/lock unavailable/i);
  assert.equal(f.events().length,1);
  assert(fs.existsSync(path.join(f.capture,'.observation-lock')));
});

function exportBundle(f,plan,result,target,overrides={}){
  const args=['export-bundle','--capture',f.capture,'--plan-pin',plan.plan_sha256,
    '--review-pin',overrides.reviewPin||result.review_sha256,
    '--review-file-pin',overrides.reviewFilePin||result.invocation_artifact_file_sha256,
    '--bundle',target];
  if(overrides.confirmed!==false)args.push('--confirm-minimized-export');
  return f.call(args);
}

test('portable minimized export preserves exact invocation receipt and full event inventory',async t=>{
  const f=fixture(t),plan=f.load();
  await complete(f,plan);
  const result=f.finalize(plan),target=path.join(f.dir,'portable.json');
  const exported=exportBundle(f,plan,result,target);
  const raw=fs.readFileSync(target),bundle=JSON.parse(raw);
  assert.equal(exported.bundle_file_sha256,sha(raw));
  assert.equal(bundle.bundle_sha256,exported.bundle_sha256);
  assert.equal(bundle.bundle_sha256,c.digest(Object.fromEntries(Object.entries(bundle).filter(([k])=>k!=='bundle_sha256'))));
  assert.equal(bundle.review_json,fs.readFileSync(path.join(f.capture,'review.json'),'utf8'));
  assert.equal(bundle.review_file_sha256,result.invocation_artifact_file_sha256);
  assert.equal(bundle.events.length,7);
  assert.equal(bundle.events.length,f.events().length);
  assert.equal(bundle.event_inventory_sha256,f.read('review.json').event_inventory_sha256);
  assert.equal(bundle.raw_hook_payloads_included,false);
  assert.equal(bundle.private_configuration_included,false);
  assert.equal(bundle.original_business_artifacts_included,false);
  for(const secret of [f.project,'private-session','private-call','private expanded prompt','private result','synthetic result','synthetic input'])assert(!raw.toString('utf8').includes(secret));
  assert.throws(()=>exportBundle(f,plan,result,target));
  assert.deepEqual(fs.readFileSync(target),raw);
});

test('export requires explicit local confirmation, independent pins and separate destination',t=>{
  const f=fixture(t),plan=f.load(),result=f.finalize(plan,false);
  const target=path.join(f.dir,'portable.json');
  for(const overrides of [{confirmed:false},{reviewPin:p(0)},{reviewFilePin:p(0)}]){
    assert.throws(()=>exportBundle(f,plan,result,target,overrides));
    assert.equal(fs.existsSync(target),false);
  }
  for(const unsafe of [path.join(f.capture,'bundle.json'),path.join(f.project,'bundle.json')]){
    assert.throws(()=>exportBundle(f,plan,result,unsafe));
    assert.equal(fs.existsSync(unsafe),false);
  }
  assert.equal(exportBundle(f,plan,result,target).event_count,0);
});

test('export refuses modified review bytes or incomplete retained inventory',async t=>{
  const f=fixture(t),plan=f.load();
  await complete(f,plan);
  const result=f.finalize(plan),target=path.join(f.dir,'portable.json');
  const reviewPath=path.join(f.capture,'review.json'),raw=fs.readFileSync(reviewPath);
  fs.writeFileSync(reviewPath,JSON.stringify(JSON.parse(raw),null,2));
  assert.throws(()=>exportBundle(f,plan,result,target));
  const newFilePin=sha(fs.readFileSync(reviewPath));
  assert.throws(()=>exportBundle(f,plan,result,target,{reviewFilePin:newFilePin}));
  fs.writeFileSync(reviewPath,raw);
  fs.unlinkSync(f.events()[0]);
  assert.throws(()=>exportBundle(f,plan,result,target));
  assert.equal(fs.existsSync(target),false);
});
