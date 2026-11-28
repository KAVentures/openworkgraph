/* Bounded local-only artifact IO for customer-operated pilot audit commands.
 * Explicit paths only; no arbitrary traversal, URLs, credentials or overwrites.
 */
import fs from 'node:fs';
import path from 'node:path';
import {createHash,randomUUID} from 'node:crypto';
import {canonical,requireValue as need} from '../../dashboard/implementation_delivery_study.js';
import {parseStrictJson} from '../../dashboard/implementation_delivery_operator.js';

export const MAX_BYTES=16*1024*1024;
const MAX_DOCUMENT_BYTES=4*1024*1024;
const MAX_FILES=1000;
const NOFOLLOW=fs.constants.O_NOFOLLOW||0;
const decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
const PIN=/^[a-f0-9]{64}$/;
export function sha256(raw){
  return createHash('sha256').update(raw).digest('hex');
}
export function checkPin(value){
  need(typeof value==='string'&&PIN.test(value),'Independently retained lowercase SHA-256 required.');
  return value;
}
function absolute(value){
  need(typeof value==='string'&&value.length>0&&value.length<=4096&&!/[\u0000-\u001f\u007f]/.test(value),'Invalid explicit local path.');
  return path.resolve(value);
}
export function localDirectory(value){
  const p=absolute(value),st=fs.lstatSync(p);
  need(st.isDirectory()&&!st.isSymbolicLink(),'Choose a real local directory.');
  need(fs.realpathSync(p)===p,'Choose a canonical local directory without symlink ancestors.');
  return p;
}
function existingFile(value,max){
  const p=absolute(value);
  localDirectory(path.dirname(p));
  const st=fs.lstatSync(p);
  need(st.isFile()&&!st.isSymbolicLink()&&Number.isSafeInteger(st.size)&&st.size>0&&st.size<=max,'Choose a nonempty bounded regular local file.');
  return {path:p,stat:st};
}
function sameFile(a,b){
  return a.dev===b.dev&&a.ino===b.ino&&a.size===b.size&&a.mtimeMs===b.mtimeMs&&a.ctimeMs===b.ctimeMs;
}
export function readExactFile(value,max=MAX_BYTES){
  need(Number.isSafeInteger(max)&&max>=1&&max<=MAX_BYTES,'Invalid local read budget.');
  const selected=existingFile(value,max);
  const fd=fs.openSync(selected.path,fs.constants.O_RDONLY|NOFOLLOW);
  try{
    const before=fs.fstatSync(fd);
    need(before.isFile()&&sameFile(before,selected.stat),'Selected local file changed before opening.');
    const raw=Buffer.alloc(before.size+1);
    let at=0;
    while(at<raw.length){
      const read=fs.readSync(fd,raw,at,raw.length-at,null);
      if(!read)break;
      at+=read;
    }
    const after=fs.fstatSync(fd);
    need(at===before.size&&sameFile(before,after),'Selected local file changed while reading.');
    const bytes=raw.subarray(0,at);
    return {path:selected.path,bytes,sha256:sha256(bytes)};
  }finally{fs.closeSync(fd);}
}
export function readOriginalJson(value,max=MAX_BYTES,expectedFilePin=null){
  const raw=readExactFile(value,max);
  if(expectedFilePin!==null){
    checkPin(expectedFilePin);
    need(raw.sha256===expectedFilePin,'Original document byte pin differs.');
  }
  let document;
  try{document=parseStrictJson(decoder.decode(raw.bytes));}
  catch(_){throw Error('Invalid or ambiguous original local JSON document.');}
  return {document,file_sha256:raw.sha256,bytes:raw.bytes.byteLength};
}
function fileLike(selected){
  return {
    name:path.basename(selected.path),size:selected.stat.size,
    async arrayBuffer(){
      const now=existingFile(selected.path,MAX_DOCUMENT_BYTES);
      need(sameFile(now.stat,selected.stat),'Selected local artifact changed after inventory.');
      const raw=readExactFile(selected.path,MAX_DOCUMENT_BYTES);
      // Recheck identity after reading to detect replacement between calls.
      need(sameFile(fs.lstatSync(selected.path),selected.stat),'Selected artifact identity changed while reading.');
      return raw.bytes.buffer.slice(raw.bytes.byteOffset,raw.bytes.byteOffset+raw.bytes.byteLength);
    }
  };
}
export function selectArtifactFiles({paths=[],directory=null}={}){
  need(Array.isArray(paths)&&paths.length<=MAX_FILES,'Too many explicitly selected artifact files.');
  need(directory===null||paths.length===0,'Choose explicit artifact paths or one dedicated artifact directory, not both.');
  let names=paths.slice();
  if(directory!==null){
    const root=localDirectory(directory),entries=fs.readdirSync(root,{withFileTypes:true});
    need(entries.length<=MAX_FILES,'Dedicated artifact directory exceeds file-count budget.');
    // Refuse rather than silently skip any unknown entry. The directory
    // must contain only the original listed JSON artifacts, no subfolders.
    for(const entry of entries){
      need(entry.isFile()&&!entry.isSymbolicLink()&&entry.name.endsWith('.json')&&!entry.name.startsWith('.'),'Dedicated artifact directory contains an unexpected entry.');
    }
    names=entries.map(e=>path.join(root,e.name)).sort();
  }
  need(names.length<=MAX_FILES,'Artifact file selection exceeds count budget.');
  const seenPaths=new Set(),seenFiles=new Set(),files=[];
  let total=0;
  for(const name of names){
    const entry=existingFile(name,MAX_DOCUMENT_BYTES),identity=String(entry.stat.dev)+':'+String(entry.stat.ino);
    need(!seenPaths.has(entry.path)&&!seenFiles.has(identity),'Duplicate original artifact path or file identity.');
    seenPaths.add(entry.path);seenFiles.add(identity);
    total+=entry.stat.size;
    need(total<=MAX_BYTES,'Selected artifact files exceed the aggregate byte budget.');
    files.push(fileLike(entry));
  }
  return files;
}
function outputPath(value){
  const p=absolute(value),parent=localDirectory(path.dirname(p));
  need(path.basename(p).endsWith('.json')&&!path.basename(p).startsWith('.'),'Select a new explicit JSON output file.');
  need(path.dirname(p)===parent,'Output path is not a canonical local path.');
  try{fs.lstatSync(p);throw Error('Output already exists.');}
  catch(e){if(e.code!=='ENOENT')throw e;}
  return p;
}
function writeAll(fd,raw){
  let at=0;
  while(at<raw.length){
    const count=fs.writeSync(fd,raw,at,raw.length-at);
    need(count>0,'Local artifact write did not progress.');
    at+=count;
  }
}
function syncDirectory(directory){
  let fd;
  try{fd=fs.openSync(directory,fs.constants.O_RDONLY);fs.fsyncSync(fd);}
  catch(_){/* best effort only; no crash durability claim */}
  finally{if(fd!==undefined)fs.closeSync(fd);}
}
export function writeNewJson(value,document){
  const target=outputPath(value),parent=path.dirname(target);
  const raw=Buffer.from(canonical(document)+'\n','utf8');
  need(raw.byteLength>0&&raw.byteLength<=MAX_BYTES,'Output document exceeds local audit budget.');
  // Publish through a hard link rather than overwrite/rename: the final
  // destination must remain new even if another local writer wins the race.
  // If the filesystem lacks hard-link support, fail closed.
  const temp=path.join(parent,'.owg-private-audit-'+randomUUID()+'.tmp');
  let fd,created=false;
  try{
    fd=fs.openSync(temp,fs.constants.O_CREAT|fs.constants.O_EXCL|fs.constants.O_WRONLY|NOFOLLOW,0o600);
    created=true;
    writeAll(fd,raw);fs.fsyncSync(fd);fs.closeSync(fd);fd=undefined;
    fs.linkSync(temp,target);
    syncDirectory(parent);
    return {file_sha256:sha256(raw),bytes:raw.byteLength,overwrote_existing_file:false};
  }finally{
    if(fd!==undefined)fs.closeSync(fd);
    if(created)try{fs.unlinkSync(temp);}catch(_){/* private temp, not a published report */}
  }
}
