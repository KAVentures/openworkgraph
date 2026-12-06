#!/usr/bin/env node
/* Customer-controlled local Claude Code hook observer.
 * Never starts the client, changes settings, grants permissions or sends data.
 */
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createHash,randomUUID} from 'node:crypto';
import {createObserver} from '../shared/native_client_observation.mjs';
import {bundleBody,MAX_BUNDLE_BYTES} from '../shared/native_client_observation_bundle.mjs';

const sha=raw=>createHash('sha256').update(raw).digest('hex');
const c=createObserver(sha);
const SCRIPT=fileURLToPath(import.meta.url);
const MAX_FILE=8*1024*1024;
const MAX_EVENT=64*1024;
const MAX_HOOK=4*1024*1024;
const ID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
const NOFOLLOW=fs.constants.O_NOFOLLOW||0;
const decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});

function need(ok,message){
  if(!ok)throw new Error(message);
}
function decode(raw){
  return decoder.decode(raw);
}
export function strictJson(raw){
  // Hook data is untrusted. Reject duplicate decoded keys, invalid UTF-8,
  // nonfinite numbers and over-deep documents before inspecting any fields.
  const input=decode(raw);
  need(input.length<=MAX_FILE,'JSON exceeds byte budget.');
  let at=0,nodes=0;
  const number=/-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;
  function ws(){
    while(at<input.length&&' \t\r\n'.includes(input[at]))at++;
  }
  function take(ch){
    ws();need(input[at]===ch,'Invalid JSON structure.');at++;
  }
  function str(){
    ws();need(input[at]==='"','Expected JSON string.');
    const start=at++;
    while(at<input.length){
      const ch=input[at++];
      if(ch==='"')return JSON.parse(input.slice(start,at));
      if(ch==='\\'){
        need(at<input.length,'Incomplete JSON escape.');at++;
      }else need(ch.charCodeAt(0)>=32,'Unescaped control character.');
    }
    throw new Error('Unterminated JSON string.');
  }
  function value(depth){
    ws();need(++nodes<=250000&&depth<=40,'JSON complexity budget exceeded.');
    const ch=input[at];
    if(ch==='"')return str();
    if(ch==='{'){
      at++;ws();
      const out=Object.create(null);
      if(input[at]==='}'){at++;return out;}
      while(true){
        const key=str();
        need(!Object.hasOwn(out,key),'Duplicate JSON key.');
        take(':');out[key]=value(depth+1);ws();
        if(input[at]==='}'){at++;return out;}
        take(',');
      }
    }
    if(ch==='['){
      at++;ws();const out=[];
      if(input[at]===']'){at++;return out;}
      while(true){
        out.push(value(depth+1));ws();
        if(input[at]===']'){at++;return out;}
        take(',');
      }
    }
    for(const [literal,v] of [['true',true],['false',false],['null',null]]){
      if(input.startsWith(literal,at)){at+=literal.length;return v;}
    }
    number.lastIndex=at;
    const match=number.exec(input);
    need(match!==null,'Invalid JSON value.');
    at+=match[0].length;
    const n=Number(match[0]);
    need(Number.isFinite(n),'Nonfinite JSON number.');
    return n;
  }
  const result=value(0);ws();
  need(at===input.length,'Trailing JSON input.');
  return result;
}
function exactKeys(value,keys){
  need(value&&typeof value==='object'&&!Array.isArray(value)&&
    JSON.stringify(Object.keys(value).sort())===JSON.stringify(keys.slice().sort()),'Unexpected local configuration fields.');
}
function realDirectory(p){
  const absolute=path.resolve(p);
  const st=fs.lstatSync(absolute);
  need(st.isDirectory()&&!st.isSymbolicLink(),'Select a real local directory.');
  const real=fs.realpathSync(absolute);
  need(real===absolute,'Directory path must be canonical, without symlink ancestors.');
  return real;
}
function boundedFile(p,max=MAX_FILE){
  const absolute=path.resolve(p);
  const before=fs.lstatSync(absolute);
  need(before.isFile()&&!before.isSymbolicLink()&&before.size>0&&before.size<=max,'Invalid or oversized local file.');
  const fd=fs.openSync(absolute,fs.constants.O_RDONLY|NOFOLLOW);
  try{
    const st=fs.fstatSync(fd);
    need(st.isFile()&&st.size===before.size&&st.ino===before.ino&&st.dev===before.dev,'Local file changed.');
    const buffer=Buffer.alloc(st.size+1);
    let at=0;
    while(at<buffer.length){
      const n=fs.readSync(fd,buffer,at,buffer.length-at,null);
      if(!n)break;
      at+=n;
    }
    const after=fs.fstatSync(fd);
    need(at===st.size&&after.size===st.size&&after.mtimeMs===st.mtimeMs&&after.ctimeMs===st.ctimeMs,'Local file changed during read.');
    return buffer.subarray(0,at);
  }finally{fs.closeSync(fd);}
}
function jsonFile(p,max=MAX_FILE){
  return strictJson(boundedFile(p,max));
}
function writeExclusive(p,value){
  const raw=Buffer.from(c.canonical(value)+'\n','utf8');
  const fd=fs.openSync(p,fs.constants.O_CREAT|fs.constants.O_EXCL|fs.constants.O_WRONLY|NOFOLLOW,0o600);
  try{
    fs.writeFileSync(fd,raw);fs.fsyncSync(fd);
  }finally{fs.closeSync(fd);}
  return sha(raw);
}
function contains(a,b){
  const rel=path.relative(a,b);
  return rel===''||(!rel.startsWith('..'+path.sep)&&rel!=='..'&&!path.isAbsolute(rel));
}
function safeSeparate(project,capture){
  need(!contains(project,capture)&&!contains(capture,project),'Keep project and observation directory in separate directory trees.');
}
function skillFile(project,name){
  need(/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(name)&&!name.includes('--'),'Invalid reviewed skill name.');
  let current=project;
  for(const segment of ['.claude','skills',name])current=realDirectory(path.join(current,segment));
  need(JSON.stringify(fs.readdirSync(current).sort())==='["SKILL.md"]','Unexpected installed skill contents.');
  return boundedFile(path.join(current,'SKILL.md'));
}
function actualSkill(project,name){
  try{return sha(skillFile(project,name));}catch(_){return null;}
}
function safeHookPath(p){
  // Exec-form hooks may expand client-specific placeholders. Avoid ambiguity.
  need(!/[\u0000-\u001f\u007f$]/.test(p),'Use a path without control characters or dollar signs.');
  return p;
}
function hookFragment(capture,planPin){
  return {hooks:Object.fromEntries(c.TYPES.map(type=>[type,[{
    hooks:[{type:'command',command:safeHookPath(process.execPath),
      args:[safeHookPath(SCRIPT),'observe','--capture',safeHookPath(capture),'--plan-pin',planPin],
      timeout:10}]
  }]]))};
}
function loadCapture(capture,planPin,{requireProject=true}={}){
  c.pin(planPin);
  const root=realDirectory(capture);
  const config=jsonFile(path.join(root,'private-config.json'),MAX_EVENT);
  exactKeys(config,['project_path','plan_sha256']);
  need(config.plan_sha256===planPin,'Private configuration pin differs.');
  need(typeof config.project_path==='string'&&path.isAbsolute(config.project_path),'Invalid configured project path.');
  const project=requireProject?realDirectory(config.project_path):config.project_path;
  safeSeparate(project,root);
  const plan=jsonFile(path.join(root,'plan.json'),MAX_EVENT);
  c.inspectPlan(plan,planPin);
  need(c.projectMatches(plan,project),'Private project path changed.');
  const events=realDirectory(path.join(root,'events'));
  return {root,project,plan,events};
}
function locked(capture,fn){
  const root=realDirectory(capture);
  const lock=path.join(root,'.observation-lock');
  const start=Date.now();
  // Hook subprocesses can arrive together. Serialize inventory mutations
  // and closure. A crashed lock is deliberately not auto-deleted.
  while(true){
    try{fs.mkdirSync(lock,{mode:0o700});break;}
    catch(e){
      if(e.code!=='EEXIST'||Date.now()-start>2000)throw new Error('Observation capture lock unavailable.');
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,20);
    }
  }
  try{return fn(root);}
  finally{fs.rmdirSync(lock);}
}
function inventory(folder){
  const entries=fs.readdirSync(folder);
  need(entries.length<=c.MAX_EVENTS,'Observation event inventory exceeds budget.');
  return entries.map(name=>{
    need(name.endsWith('.json')&&ID.test(name.slice(0,-5)),'Unexpected observation inventory entry.');
    const event=jsonFile(path.join(folder,name),MAX_EVENT);
    need(event.event_id===name.slice(0,-5),'Observation filename and event identity differ.');
    return event;
  });
}
function readStdin(){
  const pieces=[];let total=0;
  const buffer=Buffer.alloc(64*1024);
  while(true){
    const n=fs.readSync(0,buffer,0,buffer.length,null);
    if(!n)break;
    total+=n;need(total<=MAX_HOOK,'Hook payload exceeds byte budget.');
    pieces.push(Buffer.from(buffer.subarray(0,n)));
  }
  need(total>0,'Missing hook input.');
  return Buffer.concat(pieces,total);
}
function parseArgs(argv,allowed,required,booleans=[],repeat=[]){
  const result=Object.create(null);
  for(let i=0;i<argv.length;i++){
    const token=argv[i];
    need(token.startsWith('--')&&allowed.includes(token.slice(2)),'Unexpected argument.');
    const key=token.slice(2);
    need(repeat.includes(key)||!Object.hasOwn(result,key),'Duplicate argument.');
    if(booleans.includes(key)){result[key]=true;continue;}
    const v=argv[++i];
    need(typeof v==='string'&&v.length>0&&!v.startsWith('--'),'Missing argument value.');
    if(repeat.includes(key))(result[key]??=[]).push(v);
    else result[key]=v;
  }
  need(required.every(k=>Object.hasOwn(result,k)),'Missing required argument.');
  return result;
}
function prepare(a){
  const project=realDirectory(a.project);
  const capture=path.resolve(a.capture);
  realDirectory(path.dirname(capture));safeSeparate(project,capture);
  const setupRaw=boundedFile(a.setup),setup=strictJson(setupRaw);
  const name=c.inspectSetup(setup,a['setup-pin']);
  const taskRaw=boundedFile(a.task,128*1024),taskText=decode(taskRaw);
  const policyRaw=boundedFile(a.policy);
  const plan=c.prepare({
    capture_id:randomUUID(),declared_client_version:a['client-version'],
    setup,setup_pin:a['setup-pin'],setup_file_sha256:sha(setupRaw),
    installed_skill_sha256:sha(skillFile(project,name)),project_path:project,
    task_text:taskText,task_sha256:sha(taskRaw),policy_record_sha256:sha(policyRaw),
    reviewed_tool_names:a['reviewed-tool']||[],prepared_at_ms:Date.now(),
    confirm_isolated:a['confirm-isolated']===true
  });
  const fragment=hookFragment(capture,plan.plan_sha256);
  fs.mkdirSync(capture,{mode:0o700});
  fs.mkdirSync(path.join(capture,'events'),{mode:0o700});
  writeExclusive(path.join(capture,'plan.json'),plan);
  writeExclusive(path.join(capture,'private-config.json'),{project_path:project,plan_sha256:plan.plan_sha256});
  writeExclusive(path.join(capture,'hook-fragment.json'),fragment);
  return {plan_sha256:plan.plan_sha256,skill_sha256:plan.skill_sha256,
    setup_file_sha256:plan.setup_file_sha256,task_sha256:plan.task_sha256,
    policy_record_sha256:plan.policy_record_sha256,
    settings_modified:false,client_started:false,execution_authorized:false};
}
function observe(a,raw){
  need(Buffer.isBuffer(raw)&&raw.length>0&&raw.length<=MAX_HOOK,'Invalid hook input budget.');
  const payload=strictJson(raw);
  // Capture receipt time before waiting for a concurrently active hook.
  const observed=Date.now();
  return locked(a.capture,root=>{
    const cap=loadCapture(root,a['plan-pin']);
    need(!fs.existsSync(path.join(root,'review.json')),'Observation is already closed.');
    need(fs.readdirSync(cap.events).length<c.MAX_EVENTS,'Observation event budget reached.');
    let cwd=null;
    try{if(typeof payload.cwd==='string')cwd=realDirectory(payload.cwd);}catch(_){/* retain mismatch */}
    const event=c.record(cap.plan,a['plan-pin'],payload,{
      event_id:randomUUID(),observed_at_ms:observed,resolved_cwd:cwd,payload_sha256:sha(raw)
    });
    writeExclusive(path.join(cap.events,event.event_id+'.json'),event);
  });
}
function verifyOriginals(cap,a){
  const setupRaw=boundedFile(a.setup);
  c.inspectSetup(strictJson(setupRaw),cap.plan.setup_receipt_sha256);
  need(sha(setupRaw)===cap.plan.setup_file_sha256&&
    sha(boundedFile(a.task,128*1024))===cap.plan.task_sha256&&
    sha(boundedFile(a.policy))===cap.plan.policy_record_sha256,'Original setup, command or policy record differs.');
  return a.output?sha(boundedFile(a.output)):null;
}
function finalize(a){
  return locked(a.capture,root=>{
    const cap=loadCapture(root,a['plan-pin'],{requireProject:false});
    const output=verifyOriginals(cap,a);
    let installed=null;
    try{installed=actualSkill(realDirectory(cap.project),cap.plan.skill_name);}catch(_){/* project no longer exists */}
    const final={
      closed_at_ms:Date.now(),installed_skill_sha256_after:installed,
      output_file_sha256:output,operator_confirmed_session_closed:a['confirm-session-closed']===true
    };
    const review=c.review(cap.plan,a['plan-pin'],inventory(cap.events),final);
    const rawPin=writeExclusive(path.join(root,'review.json'),review);
    return {review_sha256:review.review_sha256,invocation_artifact_file_sha256:rawPin,
      status:review.status,event_count:review.event_count,
      coverage_gaps:review.coverage_gaps,observed_deviations:review.observed_deviations,
      exact_output_bytes_match_observed_stop:review.exact_output_bytes_match_observed_stop,
      deployment_verified:false,execution_authorized:false};
  });
}
function verify(a){
  return locked(a.capture,root=>{
    // Recompute retained evidence without depending on the project surviving.
    const cap=loadCapture(root,a['plan-pin'],{requireProject:false});
    const output=verifyOriginals(cap,a);
    const raw=boundedFile(path.join(root,'review.json'),MAX_FILE);
    const saved=strictJson(raw);
    c.pin(a['review-pin']);
    need(saved.review_sha256===a['review-pin']&&saved.final?.output_file_sha256===output,'Review or original output pin differs.');
    const recomputed=c.review(cap.plan,a['plan-pin'],inventory(cap.events),saved.final);
    need(c.canonical(saved)===c.canonical(recomputed),'Observation inventory or final review changed.');
    return {review_sha256:recomputed.review_sha256,invocation_artifact_file_sha256:sha(raw),
      status:recomputed.status,exact_retained_inventory_recomputed:true,
      live_client_verified:false,execution_authorized:false};
  });
}
function exportBundle(a){
  // This is an explicit, local copy. No settings, raw payloads, private
  // project paths, or original task/source/output files are packaged.
  need(a['confirm-minimized-export']===true,'Explicit minimized export confirmation required.');
  return locked(a.capture,root=>{
    const cap=loadCapture(root,a['plan-pin'],{requireProject:false});
    const raw=boundedFile(path.join(root,'review.json'),MAX_FILE);
    const saved=strictJson(raw),events=inventory(cap.events);
    c.pin(a['review-pin']);c.pin(a['review-file-pin']);
    need(saved.review_sha256===a['review-pin']&&sha(raw)===a['review-file-pin'],'Original review pin or exact review bytes differ.');
    const recomputed=c.review(cap.plan,a['plan-pin'],events,saved.final);
    need(c.canonical(saved)===c.canonical(recomputed),'Observation inventory or final review changed.');
    const body=bundleBody(c.canonical,{
      plan:cap.plan,events,review:recomputed,reviewJson:decode(raw),reviewFileSha:sha(raw)
    });
    const bundle={...body,bundle_sha256:c.digest(body)};
    const target=path.resolve(a.bundle);
    // Keep the output outside the original capture and project directories.
    // The exported artifact is not part of the original event inventory.
    realDirectory(path.dirname(target));
    need(!contains(root,target)&&!contains(cap.project,target),'Choose a separate minimized export destination.');
    const serialized=Buffer.from(c.canonical(bundle)+'\n','utf8');
    need(serialized.length<=MAX_BUNDLE_BYTES,'Minimized export exceeds the bundle byte budget.');
    const filePin=writeExclusive(target,bundle);
    return {bundle_sha256:bundle.bundle_sha256,bundle_file_sha256:filePin,
      plan_sha256:bundle.plan_sha256,review_sha256:bundle.review_sha256,
      review_file_sha256:bundle.review_file_sha256,event_count:bundle.event_count,
      original_artifacts_included:false,execution_authorized:false,external_sharing_authorized:false};
  });
}
export function main(argv,{stdin=readStdin,stdout=x=>process.stdout.write(x+'\n')}={}){
  const [mode,...args]=argv;
  let result;
  if(mode==='prepare'){
    const required=['capture','project','setup','setup-pin','task','policy','client-version','confirm-isolated'];
    result=prepare(parseArgs(args,[...required,'reviewed-tool'],required,['confirm-isolated'],['reviewed-tool']));
  }else if(mode==='observe'){
    const required=['capture','plan-pin'];
    observe(parseArgs(args,required,required),stdin());
    // An empty successful hook response is observational, not an approval.
    return 0;
  }else if(mode==='export-bundle'){
    const required=['capture','plan-pin','review-pin','review-file-pin','bundle','confirm-minimized-export'];
    result=exportBundle(parseArgs(args,required,required,['confirm-minimized-export']));
  }else if(mode==='finalize'||mode==='verify'){
    const required=['capture','plan-pin','setup','task','policy',mode==='finalize'?'confirm-session-closed':'review-pin'];
    const parsed=parseArgs(args,[...required,'output'],required,['confirm-session-closed']);
    result=mode==='finalize'?finalize(parsed):verify(parsed);
  }else{
    throw new Error('Use prepare, observe, finalize, verify or export-bundle.');
  }
  stdout(JSON.stringify(result,null,2));
  return 0;
}
if(process.argv[1]&&pathToFileURL(path.resolve(process.argv[1])).href===import.meta.url){
  try{process.exitCode=main(process.argv.slice(2));}
  catch(_){
    // Do not leak local paths, captured inputs or model content to the client.
    process.stderr.write('OWG native observation refused; inspect exact local pins, files, hook configuration and capture state. No permission decision was issued.\n');
    process.exitCode=1;
  }
}
