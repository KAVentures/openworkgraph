import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash,webcrypto} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as D from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
import * as P from '../../dashboard/implementation_delivery_skill_portfolio.js';
import * as R from '../../dashboard/implementation_delivery_skill_release_review.js';
import * as T from '../../dashboard/implementation_delivery_skill_target_inspection.js';
import {bindTarget,captureTarget,main} from '../../scripts/owg_native_target_inspection.mjs';
import {portfolioFixtures} from './fixtures/implementation_delivery_skill_portfolio.mjs';
import {releaseFixtures} from './fixtures/implementation_delivery_skill_release_review.mjs';
import {targetFixtures} from './fixtures/implementation_delivery_skill_target_inspection.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});
const sha=raw=>createHash('sha256').update(raw).digest('hex');
const skill=Buffer.from('---\nname: draft-invoice\ndescription: "Synthetic draft only"\ndisable-model-invocation: true\n---\nSynthetic private instruction.\n');
const config=Buffer.from('{"synthetic":"private configuration"}\n');
const privateOther=Buffer.from('PRIVATE unrelated data must never be read or returned.');
const script=fileURLToPath(new URL('../../scripts/owg_native_target_inspection.mjs',import.meta.url));
async function json(file){return JSON.parse(await fs.readFile(file,'utf8'));}
async function writeJson(file,v){await fs.writeFile(file,S.canonical(v)+'\n');}
async function fixture(t){
  const temp=await fs.realpath(await fs.mkdtemp(path.join(os.tmpdir(),'owg-target-inspection-')));
  t.after(()=>fs.rm(temp,{recursive:true,force:true}));
  const project=path.join(temp,'project'),privateDir=path.join(temp,'private'),skillDir=path.join(project,'.claude','skills','draft-invoice');
  await fs.mkdir(skillDir,{recursive:true});await fs.mkdir(privateDir);
  const skillFile=path.join(skillDir,'SKILL.md'),configFile=path.join(project,'.claude','settings.json');
  await fs.writeFile(skillFile,skill);await fs.writeFile(configFile,config);
  await fs.writeFile(path.join(project,'unrelated-secret.txt'),privateOther);
  const bindingFile=path.join(privateDir,'binding.json'),requestFile=path.join(privateDir,'request.json');
  const bound=await bindTarget({project,targetId:'target_a',out:bindingFile,confirmed:true});
  const f=targetFixtures({S,D,P,R,T,portfolioFixtures,releaseFixtures}),{g,x,b}=await f.scenario({skillPin:sha(skill)});
  const request=await f.request(b,{target_binding_sha256:bound.target_binding_sha256,
    configuration_expectations:f.requestSpec().configuration_expectations.map(r=>r.slot==='project_settings'?{...r,expected_sha256:sha(config),expected_bytes:config.length}:r)});
  await writeJson(requestFile,request);
  let count=0;
  function args(changes={}){
    count++;
    return {project,requestFile,requestPin:request.request_sha256,bindingFile,bindingPin:bound.target_binding_sha256,
      operatorId:'operator_a',out:path.join(privateDir,'capture-'+count+'.json'),confirmed:true,now:()=>141+count,...changes};
  }
  async function capture(changes={}){
    const a=args(changes),summary=await captureTarget(a),v=await json(a.out);
    return {a,summary,v};
  }
  return {temp,project,privateDir,skillDir,skillFile,configFile,bindingFile,requestFile,bound,request,f,g,x,b,args,capture};
}
test('local binding file and capture reveal no local path or original bytes',async t=>{
  const g=await fixture(t),binding=await json(g.bindingFile),before=await fs.readFile(g.skillFile),cfg=await fs.readFile(g.configFile);
  await T.inspectTargetBinding(binding,g.bound.target_binding_sha256);
  const {a,summary,v}=await g.capture(),raw=await fs.readFile(a.out,'utf8');
  assert.equal(summary.all_selected_file_expectations_match,true);
  assert.equal(v.rows.find(r=>r.slot==='skill').observed_sha256,sha(skill));
  assert.equal(v.rows.find(r=>r.slot==='project_settings').observed_sha256,sha(config));
  assert(!raw.includes(g.project));assert(!raw.includes(binding.nonce));assert(!raw.includes('Synthetic private instruction'));
  assert(!raw.includes('private configuration'));assert(!raw.includes('PRIVATE unrelated data'));
  assert.equal(summary.capture_file_sha256,sha(raw));assert.equal(v.deployment_verified,false);assert.equal(v.execution_authorized,false);
  assert.deepEqual(await fs.readFile(g.skillFile),before);assert.deepEqual(await fs.readFile(g.configFile),cfg);
  assert.deepEqual((await fs.readdir(g.skillDir)).sort(),['SKILL.md']);
  await T.inspectTargetCapture(g.request,g.request.request_sha256,v,v.capture_sha256);
  const current=await g.f.basis(g.g,g.x.h,145),review=await T.makeTargetReview(current,g.request,g.request.request_sha256,[{capture:v,capture_sha256:v.capture_sha256}],true);
  assert.equal(review.target_review_state,'selected_files_match_current_declared_expectation');
});
test('repeated reads report changed config and additional selected skill directory members',async t=>{
  const g=await fixture(t),first=await g.capture();
  await fs.writeFile(g.configFile,'changed');
  await fs.writeFile(path.join(g.skillDir,'extra.md'),'PRIVATE additional skill content');
  const second=await g.capture();
  assert.equal(first.v.all_selected_file_expectations_match,true);assert.equal(second.v.all_selected_file_expectations_match,false);
  assert.equal(second.v.skill_directory_state,'unexpected_members');
  assert.equal(second.v.rows.find(r=>r.slot==='project_settings').match_state,'different_bytes');
  assert(!S.canonical(second.v).includes('extra.md'));
  const current=await g.f.basis(g.g,g.x.h,145),review=await T.makeTargetReview(current,g.request,g.request.request_sha256,
    [first,second].map(({v})=>({capture:v,capture_sha256:v.capture_sha256})),true);
  assert.equal(review.target_review_state,'selected_file_discrepancy');
  assert.equal(review.historical_discrepancy_capture_count,1);
});
test('missing selected skill and unexpected fixed configuration are explicit',async t=>{
  const g=await fixture(t);await fs.rm(g.skillDir,{recursive:true});
  await fs.writeFile(path.join(g.project,'.mcp.json'),'{}');
  const {v}=await g.capture();
  assert.equal(v.skill_directory_state,'absent');
  assert.equal(v.rows.find(r=>r.slot==='skill').match_state,'missing_expected');
  assert.equal(v.rows.find(r=>r.slot==='project_mcp').match_state,'unexpected_present');
});
test('wrong target directory or changed directory identity is refused',async t=>{
  const g=await fixture(t),other=path.join(g.temp,'other');await fs.mkdir(other);
  await assert.rejects(()=>captureTarget(g.args({project:other})));
  await fs.rename(g.project,path.join(g.temp,'old-project'));await fs.mkdir(g.project);
  await assert.rejects(()=>captureTarget(g.args()));
});
test('symlink file and symlink ancestor never produce an observed hash',async t=>{
  const g=await fixture(t),outside=path.join(g.temp,'outside.txt');await fs.writeFile(outside,'PRIVATE outside');
  await fs.unlink(g.configFile);
  try{await fs.symlink(outside,g.configFile,'file');}catch(e){if(['EPERM','EACCES','ENOSYS'].includes(e.code)){t.skip('symlink unavailable');return;}throw e;}
  const a=await g.capture();assert.equal(a.v.rows.find(r=>r.slot==='project_settings').file_state,'unreadable_or_unsafe');
  assert.equal(a.v.rows.find(r=>r.slot==='project_settings').observed_sha256,null);
  await fs.rename(path.join(g.project,'.claude'),path.join(g.temp,'external-claude'));
  await fs.symlink(path.join(g.temp,'external-claude'),path.join(g.project,'.claude'),'junction');
  const b=await g.capture();
  assert.equal(b.v.skill_directory_state,'unreadable_or_unsafe');assert.equal(b.v.rows.find(r=>r.slot==='skill').observed_sha256,null);
});
test('hard-linked, oversized and directory-shaped selected files are not hashed',async t=>{
  const g=await fixture(t),outside=path.join(g.temp,'outside.txt');await fs.writeFile(outside,'PRIVATE outside');
  await fs.unlink(g.configFile);
  try{await fs.link(outside,g.configFile);}catch(e){if(['EPERM','EACCES','ENOSYS','EXDEV'].includes(e.code)){t.skip('hard links unavailable');return;}throw e;}
  const a=await g.capture();assert.equal(a.v.rows.find(r=>r.slot==='project_settings').file_state,'unreadable_or_unsafe');
  await fs.unlink(g.configFile);await fs.writeFile(g.configFile,'');await fs.truncate(g.configFile,T.MAX_READ_BYTES+1);
  const b=await g.capture();assert.equal(b.v.rows.find(r=>r.slot==='project_settings').observed_sha256,null);
  await fs.unlink(g.configFile);await fs.mkdir(g.configFile);
  const c=await g.capture();assert.equal(c.v.rows.find(r=>r.slot==='project_settings').file_state,'unreadable_or_unsafe');
});
test('empty configuration file is observed as exact zero bytes when expected',async t=>{
  const g=await fixture(t);await fs.writeFile(g.configFile,'');
  const r=await g.f.request(g.b,{target_binding_sha256:g.bound.target_binding_sha256,
    configuration_expectations:g.f.requestSpec().configuration_expectations.map(x=>x.slot==='project_settings'?{...x,expected_sha256:sha(''),expected_bytes:0}:x)});
  await writeJson(g.requestFile,r);
  const {v}=await g.capture({requestPin:r.request_sha256});
  assert.equal(v.rows.find(x=>x.slot==='project_settings').observed_bytes,0);assert.equal(v.all_selected_file_expectations_match,true);
});
test('explicit consent and separate exclusive output required; original outputs preserved',async t=>{
  const g=await fixture(t),first=await g.capture(),raw=await fs.readFile(first.a.out);
  await assert.rejects(()=>captureTarget(g.args({confirmed:false})));
  await assert.rejects(()=>captureTarget(g.args({out:first.a.out})));
  assert.deepEqual(await fs.readFile(first.a.out),raw);
  const inProject=path.join(g.project,'capture.json');await assert.rejects(()=>captureTarget(g.args({out:inProject})));
  await assert.rejects(()=>fs.stat(inProject),{code:'ENOENT'});
  await assert.rejects(()=>bindTarget({project:g.project,targetId:'target_b',out:g.bindingFile,confirmed:true}));
  await assert.rejects(()=>bindTarget({project:g.project,targetId:'target_b',out:inProject,confirmed:true}));
});
test('request and binding pins, duplicate keys and input location validated',async t=>{
  const g=await fixture(t);
  await assert.rejects(()=>captureTarget(g.args({requestPin:'0'.repeat(64)})));
  await assert.rejects(()=>captureTarget(g.args({bindingPin:'0'.repeat(64)})));
  const bad=path.join(g.privateDir,'bad.json');await fs.writeFile(bad,'{"format":"x","format":"y"}');
  await assert.rejects(()=>captureTarget(g.args({requestFile:bad})));
  const inside=path.join(g.project,'request.json');await writeJson(inside,g.request);
  await assert.rejects(()=>captureTarget(g.args({requestFile:inside})));
  const binding=await json(g.bindingFile);await writeJson(g.bindingFile,{...binding,nonce:'0'.repeat(64)});
  await assert.rejects(()=>captureTarget(g.args()));
});
test('declared clock before request or backwards across capture is refused',async t=>{
  const g=await fixture(t);await assert.rejects(()=>captureTarget(g.args({now:()=>139})));
  const readings=[143,142];await assert.rejects(()=>captureTarget(g.args({now:()=>readings.shift()})));
});
test('command-line help and malformed arguments are safe, actual capture writes only selected receipt',async t=>{
  const g=await fixture(t),help=spawnSync(process.execPath,[script,'--help'],{encoding:'utf8'});
  assert.equal(help.status,0);assert(help.stdout.includes('confirm-read-only'));
  const out=path.join(g.privateDir,'cli-capture.json'),args=[script,'capture','--project',g.project,'--request',g.requestFile,
    '--request-sha256',g.request.request_sha256,'--binding',g.bindingFile,'--binding-sha256',g.bound.target_binding_sha256,'--operator-id','operator_a','--out',out];
  const denied=spawnSync(process.execPath,args,{encoding:'utf8'});assert.equal(denied.status,1);assert(!denied.stderr.includes(g.project));
  await assert.rejects(()=>fs.stat(out),{code:'ENOENT'});
  const result=spawnSync(process.execPath,[...args,'--confirm-read-only'],{encoding:'utf8'});assert.equal(result.status,0,result.stderr);
  const summary=JSON.parse(result.stdout),v=await json(out);
  assert.equal(summary.capture_sha256,v.capture_sha256);assert.equal(v.execution_authorized,false);
  assert.equal(v.capture_within_original_declared_release_window,false);
  await assert.rejects(()=>main(['bind','--project',g.project,'--project',g.project],{stdout:()=>{}}));
});
