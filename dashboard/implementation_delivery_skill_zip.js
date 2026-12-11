/* Browser-local exact OWG native archive intake.
 * The current producer uses three canonical stored ZIP members. Decode only
 * that narrow format, and reconstruct all ZIP metadata before accepting.
 * No general extraction, compression, filesystem writes or network calls.
 */
import {canonical,digest,exact,integer,pin,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import {parseStrictJson} from './implementation_delivery_operator.js';
import {inspectPackage,hashText} from './implementation_delivery_manual_client.js';

export const MAX_MEMBERS_BYTES=256*1024;
export const MAX_ARCHIVE_BYTES=MAX_MEMBERS_BYTES+4096;
export const INSPECTION='openworkgraph.native-skill-archive-inspection.v1';
export const PACKAGE='openworkgraph.ai-shadow-skill-package.v1';
const MANIFEST='manifest.json',MANUAL='CHATGPT_INSTRUCTIONS.md';
const NAME=/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/;
const encoder=new TextEncoder(),decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
const LOCAL=0x04034b50,CENTRAL=0x02014b50,EOCD=0x06054b50,MODE=0x81800000;
const DOS_DATE=33,VERSION=20,MADE_BY=(3<<8)|VERSION;
const MAX_ENTRIES=3;

function safeName(name){
  need(typeof name==='string'&&NAME.test(name)&&!name.includes('--'),'Invalid existing native skill name.');
  return name;
}
export function memberPaths(name){
  return [MANUAL,'claude/'+safeName(name)+'/SKILL.md',MANIFEST].sort();
}
function checkedBytes(raw,limit=MAX_ARCHIVE_BYTES){
  need(raw instanceof Uint8Array&&raw.byteLength>0&&raw.byteLength<=limit,'Choose a bounded exact archive byte array.');
  return raw;
}
function decoded(raw){
  checkedBytes(raw,MAX_MEMBERS_BYTES);
  let text;
  try{text=decoder.decode(raw);}catch(_){throw Error('Archive member is not exact UTF-8.');}
  need(sameBytes(encoder.encode(text),raw),'Archive member UTF-8 bytes cannot be reconstructed.');
  return text;
}
export function sameBytes(a,b){
  if(!(a instanceof Uint8Array)||!(b instanceof Uint8Array)||a.byteLength!==b.byteLength)return false;
  for(let i=0;i<a.length;i++)if(a[i]!==b[i])return false;
  return true;
}
export async function hashBytes(raw){
  checkedBytes(raw);
  const bytes=await crypto.subtle.digest('SHA-256',raw);
  return Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,'0')).join('');
}
export async function readArchiveFile(file){
  need(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=MAX_ARCHIVE_BYTES&&
    typeof file.arrayBuffer==='function','Choose the bounded original OWG ZIP.');
  const raw=new Uint8Array(await file.arrayBuffer());
  need(raw.byteLength===file.size,'Archive size changed while reading.');
  return checkedBytes(raw);
}
const CRC_TABLE=(()=>{
  const values=new Uint32Array(256);
  for(let n=0;n<256;n++){
    let c=n;for(let i=0;i<8;i++)c=(c&1)?(0xedb88320^(c>>>1)):(c>>>1);
    values[n]=c>>>0;
  }
  return values;
})();
export function crc32(raw){
  let c=0xffffffff;
  for(const b of raw)c=CRC_TABLE[(c^b)&255]^(c>>>8);
  return (c^0xffffffff)>>>0;
}
function view(raw){return new DataView(raw.buffer,raw.byteOffset,raw.byteLength);}
function concat(parts,total){
  const result=new Uint8Array(total);let at=0;
  for(const p of parts){result.set(p,at);at+=p.length;}
  need(at===total,'Archive byte inventory differs.');
  return result;
}
function localHeader(name,raw){
  const bytes=new Uint8Array(30),v=view(bytes);
  v.setUint32(0,LOCAL,true);v.setUint16(4,VERSION,true);v.setUint16(12,DOS_DATE,true);
  v.setUint32(14,crc32(raw),true);v.setUint32(18,raw.length,true);v.setUint32(22,raw.length,true);
  v.setUint16(26,name.length,true);return bytes;
}
function centralHeader(name,raw,offset){
  const bytes=new Uint8Array(46),v=view(bytes);
  v.setUint32(0,CENTRAL,true);v.setUint16(4,MADE_BY,true);v.setUint16(6,VERSION,true);
  v.setUint16(14,DOS_DATE,true);v.setUint32(16,crc32(raw),true);
  v.setUint32(20,raw.length,true);v.setUint32(24,raw.length,true);v.setUint16(28,name.length,true);
  v.setUint32(38,MODE,true);v.setUint32(42,offset,true);return bytes;
}
function endRecord(centralSize,offset){
  const bytes=new Uint8Array(22),v=view(bytes);
  v.setUint32(0,EOCD,true);v.setUint16(8,MAX_ENTRIES,true);v.setUint16(10,MAX_ENTRIES,true);
  v.setUint32(12,centralSize,true);v.setUint32(16,offset,true);return bytes;
}
function validatePaths(paths){
  need(Array.isArray(paths)&&paths.length===3&&paths.includes(MANIFEST)&&paths.includes(MANUAL),'Expected three exact OWG package paths.');
  const other=paths.find(p=>p!==MANIFEST&&p!==MANUAL);
  const match=typeof other==='string'&&/^claude\/([a-z0-9-]+)\/SKILL\.md$/.exec(other);
  need(match,'Unexpected archive member path.');safeName(match[1]);
  need(equal(paths.slice().sort(),memberPaths(match[1])),'Unexpected exact archive inventory.');
  return match[1];
}
export function canonicalZip(members){
  need(members&&typeof members==='object'&&!Array.isArray(members),'Invalid archive members.');
  const paths=Object.keys(members).sort();validatePaths(paths);
  let total=0;
  for(const path of paths){checkedBytes(members[path],MAX_MEMBERS_BYTES);total+=members[path].length;}
  need(total<=MAX_MEMBERS_BYTES,'Package member bytes exceed budget.');
  const local=[],central=[];let offset=0,centralSize=0;
  for(const path of paths){
    const name=encoder.encode(path),raw=members[path],header=localHeader(name,raw),directory=centralHeader(name,raw,offset);
    local.push(header,name,raw);central.push(directory,name);
    offset+=header.length+name.length+raw.length;centralSize+=directory.length+name.length;
  }
  return checkedBytes(concat([...local,...central,endRecord(centralSize,offset)],offset+centralSize+22));
}
export function decodeCanonicalZip(raw){
  checkedBytes(raw);const v=view(raw),members=Object.create(null),paths=[];
  let at=0,total=0;
  // Only local entries are read. The entire directory, headers, flags,
  // offsets, dates, CRC, modes and end record are independently rebuilt.
  for(let i=0;i<MAX_ENTRIES;i++){
    need(at+30<=raw.length&&v.getUint32(at,true)===LOCAL,'Missing canonical local archive header.');
    need(v.getUint16(at+4,true)===VERSION&&v.getUint16(at+6,true)===0&&v.getUint16(at+8,true)===0&&
      v.getUint16(at+10,true)===0&&v.getUint16(at+12,true)===DOS_DATE&&v.getUint16(at+28,true)===0,
      'Unexpected local archive member representation.');
    const length=v.getUint32(at+18,true),declared=v.getUint32(at+22,true),nameLength=v.getUint16(at+26,true);
    need(length===declared&&length>0&&length<=MAX_MEMBERS_BYTES&&nameLength>0&&nameLength<=100,
      'Invalid stored member bounds.');
    const nameAt=at+30,bodyAt=nameAt+nameLength,end=bodyAt+length;
    need(end<=raw.length,'Truncated stored member.');
    const name=decoded(raw.subarray(nameAt,bodyAt));
    need(/^[A-Za-z0-9_./-]+$/.test(name)&&!Object.hasOwn(members,name),'Invalid or duplicate archive path.');
    const body=raw.slice(bodyAt,end);
    need(crc32(body)===v.getUint32(at+14,true),'Stored member CRC differs.');
    total+=length;need(total<=MAX_MEMBERS_BYTES,'Archive members exceed byte budget.');
    members[name]=body;paths.push(name);at=end;
  }
  validatePaths(paths);
  need(sameBytes(canonicalZip(members),raw),'Archive differs from the original deterministic OWG representation.');
  return members;
}
function skillStructure(skill,name,manual){
  const lines=skill.split('\n');
  need(lines.length>=8&&lines[0]==='---'&&lines[1]==='name: '+name&&lines[2].startsWith('description: ')&&
    lines[3]==='disable-model-invocation: true'&&lines[4]==='---'&&lines[5]==='',
    'Unexpected reviewed manual-invocation skill header.');
  const description=parseStrictJson(lines[2].slice('description: '.length));
  need(typeof description==='string'&&description.trim().length>0&&Array.from(description).length<=200&&
    !/[\u0000-\u001f]/.test(description),'Invalid reviewed skill description.');
  need(lines.slice(6).join('\n')===manual,'Manual instructions differ from exact reviewed skill body.');
  need(!/!\s*\x60|\x60{3,}\s*!/.test(skill+'\n'+description),'Dynamic shell injection is not permitted.');
  return description;
}
export async function inspectMembers(members,packagePin){
  pin(packagePin,'independent reviewed package pin');
  const paths=Object.keys(members).sort(),name=validatePaths(paths),skillPath='claude/'+name+'/SKILL.md';
  let total=0;for(const p of paths){checkedBytes(members[p],MAX_MEMBERS_BYTES);total+=members[p].length;}
  need(total<=MAX_MEMBERS_BYTES,'Package member byte budget exceeded.');
  const manifestRaw=decoded(members[MANIFEST]),manifest=parseStrictJson(manifestRaw);
  need(manifestRaw===canonical(manifest),'Original package manifest is not canonical.');
  need(manifest.name===name,'Package name differs from exact member path.');
  const manual=decoded(members[MANUAL]),skill=decoded(members[skillPath]);
  await inspectPackage(manifest,packagePin,manual);
  const description=skillStructure(skill,name,manual);
  const pins=Object.create(null);
  for(const path of paths)pins[path]={sha256:await hashBytes(members[path]),bytes:members[path].length};
  for(const p of [MANUAL,skillPath])need(equal(manifest.files[p],pins[p]),'Exact reviewed member bytes differ.');
  return {manifest,description,rendered_files:{[MANUAL]:manual,[skillPath]:skill},member_pins:pins};
}
function receiptBody(checked,raw,archivePin){
  const m=checked.manifest;
  return {archive_file_sha256:archivePin,archive_bytes:raw.length,package_sha256:m.package_sha256,
    packet_sha256:m.packet_sha256,proposal_sha256:m.proposal_sha256,draft_sha256:m.draft_sha256,name:m.name,
    members:checked.member_pins,exact_original_archive_verified:true,extraction_performed:false,
    installation_performed:false,source_authenticity_verified:false,client_permissions_verified:false,
    deployment_verified:false,execution_authorized:false};
}
export async function inspectArchive(raw,archivePin,packagePin){
  checkedBytes(raw);pin(archivePin,'independent archive byte pin');
  need(await hashBytes(raw)===archivePin,'Exact original archive bytes differ.');
  const members=decodeCanonicalZip(raw),checked=await inspectMembers(members,packagePin);
  const inspection=await seal(INSPECTION,receiptBody(checked,raw,archivePin),'inspection_sha256');
  return {...checked,inspection};
}
export async function restoreArchive(material,archivePin,packagePin){
  exact(material,['manifest','rendered_files'],'original native archive material');
  const name=safeName(material.manifest?.name),paths=memberPaths(name);
  exact(material.rendered_files,paths.filter(p=>p!==MANIFEST),'exact reviewed rendered files');
  const members=Object.create(null);
  for(const path of paths){
    const raw=path===MANIFEST?canonical(material.manifest):material.rendered_files[path];
    need(typeof raw==='string'&&raw.length>0&&raw.length<=MAX_MEMBERS_BYTES,'Invalid original archive member text.');
    members[path]=encoder.encode(raw);
    need(decoded(members[path])===raw,'Original archive member contains invalid Unicode.');
  }
  const bytes=canonicalZip(members),checked=await inspectArchive(bytes,archivePin,packagePin);
  return {...checked,bytes};
}
export async function verifyArchiveInspection(receipt,expected,raw,archivePin,packagePin){
  await verify(receipt,expected,INSPECTION,'inspection_sha256');
  const checked=await inspectArchive(raw,archivePin,packagePin);
  need(equal(receipt,checked.inspection),'Exact original archive inspection differs.');
  return checked;
}
