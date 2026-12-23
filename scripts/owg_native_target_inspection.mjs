#!/usr/bin/env node
/* Read-only company-managed native target file inspection. All writes are
 * exclusive private/minimized artifacts outside the inspected project.
 * No client process, source provider, permission or settings is changed.
 */
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash,randomBytes,webcrypto} from 'node:crypto';
import {canonical,ident,requireValue as need} from '../dashboard/implementation_delivery_study.js';
import {parseStrictJson} from '../dashboard/implementation_delivery_operator.js';
import {makeTargetBinding,inspectTargetBinding,inspectTargetRequest,selectedTargetPaths,makeTargetCapture,MAX_READ_BYTES}
  from '../dashboard/implementation_delivery_skill_target_inspection.js';

if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});
const sha=raw=>createHash('sha256').update(raw).digest('hex');
const NOFOLLOW=fs.constants.O_NOFOLLOW||0,NONBLOCK=fs.constants.O_NONBLOCK||0;
const decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
const samePath=(a,b)=>path.relative(a,b)==='';
const sameIdentity=(a,b)=>a.dev===b.dev&&a.ino===b.ino;
const sameSnapshot=(a,b)=>sameIdentity(a,b)&&a.size===b.size&&a.mtimeNs===b.mtimeNs&&a.ctimeNs===b.ctimeNs&&a.mode===b.mode&&a.nlink===b.nlink;
function selectedPath(value){
  need(typeof value==='string'&&value.length>0&&value.length<=4096&&!/[\x00-\x1f\x7f]/.test(value),'Invalid explicit local path.');
  return path.resolve(value);
}
function stat(file){return fs.lstatSync(file,{bigint:true});}
function realDirectory(file){
  const p=selectedPath(file),s=stat(p);
  need(s.isDirectory()&&!s.isSymbolicLink()&&samePath(fs.realpathSync.native(p),p),'Select a real local directory with no symbolic-link ancestors.');
  return {path:fs.realpathSync.native(p),stat:s};
}
function ensureDirectory(snapshot,full=false){
  const s=stat(snapshot.path);
  need(s.isDirectory()&&!s.isSymbolicLink()&&(full?sameSnapshot(s,snapshot.stat):sameIdentity(s,snapshot.stat))&&
    samePath(fs.realpathSync.native(snapshot.path),snapshot.path),'Selected local directory changed.');
}
function inside(root,candidate){
  const rel=path.relative(root,candidate);
  return rel===''||(!path.isAbsolute(rel)&&rel!=='..'&&!rel.startsWith('..'+path.sep));
}
function outside(root,file){
  const p=selectedPath(file),parent=realDirectory(path.dirname(p));
  need(!inside(root.path,p)&&!inside(root.path,parent.path),'Keep private input and output artifacts outside the inspected project.');
  return {path:p,parent};
}
/* Read a bounded regular single-link file. O_NOFOLLOW is used when the
 * platform provides it; ancestor checks are repeated before and after the
 * open/read. This is not a transactional snapshot against a hostile writer. */
function readRegular(file,parent,limit=MAX_READ_BYTES){
  ensureDirectory(parent);
  const initial=stat(file);
  need(initial.isFile()&&!initial.isSymbolicLink()&&initial.nlink===1n&&initial.size>=0n&&
    initial.size<=BigInt(limit),'Unsafe or oversized selected file.');
  need(samePath(fs.realpathSync.native(file),file),'Selected file resolves through a symbolic link.');
  let fd;
  try{
    fd=fs.openSync(file,fs.constants.O_RDONLY|NOFOLLOW|NONBLOCK);
    const before=fs.fstatSync(fd,{bigint:true});
    need(before.isFile()&&sameSnapshot(initial,before),'Selected file changed before opening.');
    const length=Number(before.size),raw=Buffer.alloc(length+1);
    let at=0;
    while(at<raw.length){
      const n=fs.readSync(fd,raw,at,Math.min(raw.length-at,65536),null);
      if(!n)break;
      at+=n;
    }
    const after=fs.fstatSync(fd,{bigint:true});
    need(at===length&&sameSnapshot(before,after)&&sameSnapshot(after,stat(file))&&
      samePath(fs.realpathSync.native(file),file),'Selected file changed during bounded read.');
    ensureDirectory(parent);
    return raw.subarray(0,length);
  }finally{if(fd!==undefined)fs.closeSync(fd);}
}
function readPrivateJson(root,file){
  const p=outside(root,file),raw=readRegular(p.path,p.parent);
  need(raw.length>0,'Missing private JSON contents.');
  return parseStrictJson(decoder.decode(raw));
}
function writePrivateJson(root,file,value){
  const p=outside(root,file),raw=Buffer.from(canonical(value)+'\n','utf8');
  need(raw.length>0&&raw.length<=MAX_READ_BYTES,'Private output exceeds local byte budget.');
  ensureDirectory(root);ensureDirectory(p.parent);
  let fd;
  try{
    fd=fs.openSync(p.path,fs.constants.O_WRONLY|fs.constants.O_CREAT|fs.constants.O_EXCL|NOFOLLOW,0o600);
    const before=fs.fstatSync(fd,{bigint:true});need(before.isFile()&&before.nlink===1n,'Unexpected output file.');
    let at=0;
    while(at<raw.length){const n=fs.writeSync(fd,raw,at,raw.length-at);need(n>0,'Local artifact write did not progress.');at+=n;}
    fs.fsyncSync(fd);
    need(sameIdentity(before,stat(p.path)),'New private output identity changed.');
    ensureDirectory(p.parent);ensureDirectory(root);
  }finally{if(fd!==undefined)fs.closeSync(fd);}
  return sha(raw);
}
function rootTag(root,nonce){
  ensureDirectory(root);
  return sha(canonical({domain:'owg-selected-native-target-root-v1',nonce,path:root.path,device:String(root.stat.dev),inode:String(root.stat.ino)}));
}
function walk(root,parts){
  ensureDirectory(root);let current=root;
  for(const name of parts){
    need(typeof name==='string'&&name!=='.'&&name!=='..'&&name!==''&&!/[\/\\]/.test(name),'Invalid fixed target path component.');
    const next=path.join(current.path,name);
    let st;
    try{st=stat(next);}catch(e){if(e.code==='ENOENT'){ensureDirectory(current);return null;}throw e;}
    need(st.isDirectory()&&!st.isSymbolicLink(),'Unsafe selected parent directory.');
    const resolved=realDirectory(next);
    need(sameIdentity(st,resolved.stat)&&inside(root.path,resolved.path),'Selected parent directory identity changed.');
    ensureDirectory(current);current=resolved;
  }
  return current;
}
function absent(slot){return {slot,file_state:'absent',observed_sha256:null,observed_bytes:null};}
function unsafe(slot){return {slot,file_state:'unreadable_or_unsafe',observed_sha256:null,observed_bytes:null};}
function observeFile(root,slot,relative){
  try{
    const parts=relative.split('/'),file=parts.pop(),parent=walk(root,parts);
    if(!parent)return absent(slot);
    const target=path.join(parent.path,file);
    try{stat(target);}catch(e){if(e.code==='ENOENT'){ensureDirectory(parent);return absent(slot);}throw e;}
    const raw=readRegular(target,parent);
    ensureDirectory(root);
    return {slot,file_state:'present',observed_sha256:sha(raw),observed_bytes:raw.length};
  }catch(_){return unsafe(slot);}
}
function observeSkillDirectory(root,skill){
  let dir;
  try{
    const parent=walk(root,['.claude','skills',skill]);
    if(!parent)return 'absent';
    dir=fs.opendirSync(parent.path);
    const first=dir.readSync(),second=dir.readSync();
    ensureDirectory(parent,true);ensureDirectory(root);
    return first?.name==='SKILL.md'&&second===null?'exact_only':'unexpected_members';
  }catch(_){return 'unreadable_or_unsafe';}
  finally{if(dir)dir.closeSync();}
}
function minute(now){const n=now();need(Number.isSafeInteger(n)&&n>=0&&n<=1000000000,'Invalid declared local clock minute.');return n;}
export async function bindTarget({project,targetId,out,confirmed,random=()=>randomBytes(32).toString('hex')}){
  need(confirmed===true,'Explicit read-only target binding required.');
  ident(targetId,'opaque target ID');
  const root=realDirectory(project),nonce=random(),binding=await makeTargetBinding({target_id:targetId,nonce,root_tag_sha256:rootTag(root,nonce)},true);
  const filePin=writePrivateJson(root,out,binding);
  return {target_id:targetId,target_binding_sha256:binding.binding_sha256,binding_file_sha256:filePin,
    private_binding_file_created:true,root_path_included:false,execution_authorized:false};
}
export async function captureTarget({project,requestFile,requestPin,bindingFile,bindingPin,operatorId,out,confirmed,
  now=()=>Math.floor(Date.now()/60000),random=()=>randomBytes(16).toString('hex')}){
  need(confirmed===true,'Explicit read-only selected target capture required.');
  ident(operatorId,'opaque local operator');
  const root=realDirectory(project),request=readPrivateJson(root,requestFile),binding=readPrivateJson(root,bindingFile);
  await inspectTargetRequest(request,requestPin);await inspectTargetBinding(binding,bindingPin);
  need(binding.binding_sha256===request.target_binding_sha256&&binding.target_id===request.target_id&&
    binding.root_tag_sha256===rootTag(root,binding.nonce),'Private binding does not match the explicitly selected target directory.');
  const started=minute(now);
  need(started>=request.declared_issued_minute,'Local clock precedes declared inspection issue minute.');
  const initialDirectory=observeSkillDirectory(root,request.skill_name);
  const observations=selectedTargetPaths(request).map(({slot,relative_path})=>observeFile(root,slot,relative_path));
  const followingDirectory=observeSkillDirectory(root,request.skill_name);
  const skill_directory_state=initialDirectory===followingDirectory?followingDirectory:'unreadable_or_unsafe';
  // If directory state moved across reads, do not claim a matching skill
  // even when one intermediate file read happened to match the digest.
  if(skill_directory_state==='unreadable_or_unsafe')observations[0]=unsafe('skill');
  ensureDirectory(root);need(binding.root_tag_sha256===rootTag(root,binding.nonce),'Selected target root changed during observation.');
  const finished=minute(now);
  const capture=await makeTargetCapture(request,requestPin,{operator_id:operatorId,run_id:random(),
    declared_capture_started_minute:started,declared_capture_finished_minute:finished,skill_directory_state,observations},true);
  const filePin=writePrivateJson(root,out,capture);
  return {target_id:request.target_id,request_sha256:requestPin,capture_sha256:capture.capture_sha256,capture_file_sha256:filePin,
    all_selected_file_expectations_match:capture.all_selected_file_expectations_match,
    capture_within_original_declared_release_window:capture.capture_within_original_declared_release_window,
    project_changed:false,execution_authorized:false};
}
function args(argv,required){
  const out=Object.create(null),known=new Set(required);
  for(let i=0;i<argv.length;i++){
    const token=argv[i];need(token.startsWith('--'),'Use explicit named arguments.');
    const key=token.slice(2);need(known.has(key)&&!Object.hasOwn(out,key),'Unknown or duplicate argument.');
    if(key==='confirm-read-only'){out[key]=true;continue;}
    const value=argv[++i];need(typeof value==='string'&&value.length>0&&!value.startsWith('--'),'Missing explicit argument value.');
    out[key]=value;
  }
  need(required.every(k=>Object.hasOwn(out,k)),'Missing required named arguments.');
  return out;
}
const HELP='Use bind --project DIR --target-id ID --out PRIVATE_JSON --confirm-read-only, or capture --project DIR --request JSON --request-sha256 PIN --binding PRIVATE_JSON --binding-sha256 PIN --operator-id ID --out RECEIPT_JSON --confirm-read-only.';
export async function main(argv,{stdout=x=>process.stdout.write(x+'\n')}={}){
  const [mode,...rest]=argv;
  if(mode==='--help'||mode==='help'){stdout(HELP);return 0;}
  let result;
  if(mode==='bind'){
    const a=args(rest,['project','target-id','out','confirm-read-only']);
    result=await bindTarget({project:a.project,targetId:a['target-id'],out:a.out,confirmed:a['confirm-read-only']});
  }else if(mode==='capture'){
    const a=args(rest,['project','request','request-sha256','binding','binding-sha256','operator-id','out','confirm-read-only']);
    result=await captureTarget({project:a.project,requestFile:a.request,requestPin:a['request-sha256'],bindingFile:a.binding,
      bindingPin:a['binding-sha256'],operatorId:a['operator-id'],out:a.out,confirmed:a['confirm-read-only']});
  }else throw Error(HELP);
  stdout(JSON.stringify(result,null,2));return 0;
}
if(process.argv[1]&&pathToFileURL(path.resolve(process.argv[1])).href===import.meta.url){
  try{process.exitCode=await main(process.argv.slice(2));}
  catch(_){
    // Avoid leaking paths, file contents or untrusted parser errors.
    process.stderr.write('OWG target inspection refused; review exact local inputs, independent pins, binding and selected project. No execution permission was issued.\n');
    process.exitCode=1;
  }
}
