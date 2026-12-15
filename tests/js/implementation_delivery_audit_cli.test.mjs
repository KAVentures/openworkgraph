/* Actual local filesystem + subprocess regression for the portable audit CLI. */
import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {createHash,webcrypto} from 'node:crypto';
import * as s from '../../dashboard/implementation_delivery_study.js';
import * as d from '../../dashboard/implementation_delivery_execution.js';
import * as o from '../../dashboard/implementation_delivery_operator.js';
import * as session from '../../dashboard/implementation_delivery_session.js';
import * as review from '../../dashboard/implementation_delivery_acceptance.js';
import * as audit from '../../dashboard/implementation_delivery_audit.js';
import * as intake from '../../dashboard/implementation_delivery_audit_intake.js';
import * as remediation from '../../dashboard/implementation_delivery_remediation.js';
import {readExactFile,readOriginalJson,selectArtifactFiles,writeNewJson,MAX_BYTES} from '../../scripts/lib/owg_private_artifact_io.mjs';

if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});
const script=fileURLToPath(new URL('../../scripts/owg_implementation_delivery_audit.mjs',import.meta.url));
const p=n=>n.toString(16).repeat(64);
const sha=raw=>createHash('sha256').update(raw).digest('hex');
function temp(t){
  const root=fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()),'owg-delivery-private-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  return root;
}
function write(root,name,doc){
  const target=path.join(root,name),raw=Buffer.from(JSON.stringify(doc,null,2)+'\n');
  fs.writeFileSync(target,raw,{mode:0o600});
  return {path:target,pin:sha(raw)};
}
function read(target){return JSON.parse(fs.readFileSync(target,'utf8'));}
function invoke(args){
  const out=spawnSync(process.execPath,[script,...args],{encoding:'utf8',timeout:45000,maxBuffer:2*1024*1024});
  assert.equal(out.error,undefined);
  assert.equal(out.signal,null);
  return out;
}
function success(args){
  const out=invoke(args);
  assert.equal(out.status,0,out.stderr);
  assert.equal(out.stderr,'');
  const result=JSON.parse(out.stdout);
  assert.equal(result.source_reads_performed,false);
  assert.equal(result.external_model_invoked,false);
  assert.equal(result.grade_changed,false);
  assert.equal(result.execution_authorized,false);
  assert.equal(result.deployment_authorized,false);
  assert.equal(result.external_sharing_authorized,false);
  return {result,raw:out.stdout};
}
function refusal(args){
  const out=invoke(args);
  assert.equal(out.status,2);
  assert.equal(out.stdout,'');
  assert.match(out.stderr,/OWG local delivery audit refused/);
  assert(!out.stderr.includes('owg-delivery-private-'));
  assert(!out.stderr.includes('Private reference truth'));
  return out;
}
async function fixture(t){
  const root=temp(t);
  const plan=await s.freezeStudy({study_id:'private_study',currency:'SEK',protocol_sha256:p(1),enrollment_sha256:p(2),units:[
    {unit_id:'private_unit',team_id:'private_team',workflow_family:'invoice',source_state_sha256:p(1),documentation_sha256:p(2),
      connector_scope_sha256:p(3),task_sha256:p(4),model_id:'fixture_model',model_settings_sha256:p(5),review_rubric_sha256:p(6),
      consent_record_sha256:p(7),owg_evidence_artifact_sha256:p(8),operators:{native:'private_native_operator',owg:'private_owg_operator'},
      truth:[{truth_id:'private_truth',importance:'critical',evidence_sha256:p(8),description:'Private reference truth'}]}]},true);
  const spec=d.protocolTemplate(plan,100,100);
  Object.assign(spec,{acceptance_rubric_sha256:p(9),labor_policy_sha256:p(10),cost_policy_sha256:p(11)});
  const protocol=await d.freezeProtocol(plan,plan.plan_sha256,spec,true);
  let state=await session.begin(plan,plan.plan_sha256);
  state=await session.setProtocol(state,protocol,protocol.protocol_sha256);
  const order=await o.makeWorkOrder(plan,plan.plan_sha256,protocol,protocol.protocol_sha256,'private_unit','owg',true);
  const ret=o.workReturnTemplate(order);
  ret.request_sha256=p(12);ret.output_sha256=p(13);ret.assigned_context_only_declared=true;
  ret.scope_artifacts_matched_declared=Object.fromEntries(Object.keys(ret.scope_artifacts_matched_declared).map(k=>[k,true]));
  ret.candidates=[{candidate_id:'candidate',description:'Proposed candidate',output_sha256:p(14)}];
  const returned=await o.makeWorkReturn(order,order.order_sha256,ret,true);
  state=await session.setReturn(state,{work_order:order,order_sha256:order.order_sha256,work_return:returned,return_sha256:returned.return_sha256},returned.return_sha256);
  state=await session.generateBlind(state,true);
  const discoveryPacket=state.blind_packet;
  const grade=await o.makeGrade(discoveryPacket,discoveryPacket.packet_sha256,discoveryPacket.items[0].blind_id,
    'discovery_reviewer','matched','private_truth',p(15));
  const discoveryReturn=await o.makeGradeReturn(discoveryPacket,discoveryPacket.packet_sha256,'discovery_reviewer',[grade],true);
  state=await session.setGrades(state,discoveryReturn,discoveryReturn.grades_sha256);
  const derived=await session.derive(state),basis=derived.basis,reviewPin=derived.discovery_review.review_sha256;
  const ledger=d.ledgerTemplate(plan,derived.discovery_review),row=ledger.delivery.find(r=>r.arm==='owg');
  Object.assign(row,{status:'review_pending',candidate_id:'candidate',candidate_output_sha256:p(14),
    attempts:[{attempt_id:'try_owg',started_minute:110,finished_minute:120,status:'review_pending',skill_sha256:p(1)}]});
  const selected=[{attempt_id:'try_owg',reviewed_spec_sha256:p(2),client_setup_sha256:p(3),
    invocation_sha256:p(4),output_sha256:p(5),source_check_sha256:p(6)}];
  const {packet,key}=await review.makePacket(basis,reviewPin,protocol,protocol.protocol_sha256,ledger,selected,true);
  const returnRows=packet.items.map(i=>({blind_id:i.blind_id,disposition:'reviewed',reviewed_minute:130,review_evidence_sha256:p(7),
    artifact_matches_declared:Object.fromEntries(review.ARTIFACTS.map(k=>[k,true])),
    ...Object.fromEntries(review.FLAGS.map(k=>[k,k!=='consequential_wrong_action']))}));
  const gradeReturn=await review.makeReturn(packet,packet.packet_sha256,'delivery_reviewer',returnRows,true);
  const applied=await review.applyReturn(basis,reviewPin,protocol,protocol.protocol_sha256,ledger,
    packet,packet.packet_sha256,key,key.key_sha256,gradeReturn,gradeReturn.return_sha256,true);
  state=await session.freezeLedgerSpec(state,applied.ledger_spec);
  const studyCheckpoint=await session.checkpoint(state,true);
  const archive={packet,packet_pin:packet.packet_sha256,key,key_pin:key.key_sha256,returned:gradeReturn,return_pin:gradeReturn.return_sha256};
  const inputs={studyCheckpoint,studyCheckpointPin:studyCheckpoint.checkpoint_sha256,archives:[archive],custody:[]};
  const artifactDir=path.join(root,'originals');fs.mkdirSync(artifactDir,{mode:0o700});
  const files={
    study:write(root,'study.json',studyCheckpoint),
    packet:write(artifactDir,'original-packet.json',packet),key:write(artifactDir,'original-private-key.json',key),
    returned:write(artifactDir,'original-return.json',gradeReturn)
  };
  const inventory=await intake.inventoryFromArchives([archive],[],true);
  files.inventory=write(root,'inventory.json',inventory);
  const inventorySpec={archives:inventory.archives,custody:inventory.custody};
  files.inventorySpec=write(root,'inventory-spec.json',inventorySpec);
  return {root,artifactDir,files,archive,inputs,inventory,studyCheckpoint};
}
function archiveArgs(f,output,withReturn=true){
  return ['archive','--packet',f.files.packet.path,'--packet-pin',f.archive.packet_pin,
    '--key',f.files.key.path,'--key-pin',f.archive.key_pin,
    ...(withReturn?['--returned',f.files.returned.path,'--return-pin',f.archive.return_pin]:['--confirm-no-return']),
    '--output',output,'--confirm-private-retention'];
}
function coverageArgs(f){
  return ['coverage','--inventory',f.files.inventory.path,'--inventory-pin',f.inventory.inventory_sha256,'--confirm-local-review'];
}
function assembleArgs(f,output,files=true){
  return ['assemble','--study',f.files.study.path,'--study-pin',f.studyCheckpoint.checkpoint_sha256,
    '--inventory',f.files.inventory.path,'--inventory-pin',f.inventory.inventory_sha256,
    ...(files?['--artifact-dir',f.artifactDir]:[]),'--output',output,'--confirm-private-retention'];
}
function checkpointArgs(mode,cp,pin){
  return [mode,'--checkpoint',cp,'--checkpoint-pin',pin];
}
test('local artifact IO exact byte digest, duplicate keys and exclusive private output',t=>{
  const root=temp(t),original=write(root,'original.json',{x:1});
  assert.equal(readExactFile(original.path).sha256,original.pin);
  assert.deepEqual(readOriginalJson(original.path).document,Object.assign(Object.create(null),{x:1}));
  assert.throws(()=>readOriginalJson(original.path,MAX_BYTES,p(0)));
  const duplicate=path.join(root,'duplicate.json');
  fs.writeFileSync(duplicate,'{"x":1,"\\u0078":2}');
  assert.throws(()=>readOriginalJson(duplicate));
  const invalid=path.join(root,'invalid.json');
  fs.writeFileSync(invalid,Buffer.from([0xff,0xfe]));
  assert.throws(()=>readOriginalJson(invalid));
  const target=path.join(root,'new.json'),saved=writeNewJson(target,{z:1,a:2});
  const raw=fs.readFileSync(target);
  assert.equal(raw.toString(),'{"a":2,"z":1}\n');
  assert.equal(saved.file_sha256,sha(raw));assert.equal(saved.overwrote_existing_file,false);
  assert.throws(()=>writeNewJson(target,{replacement:true}));
  assert.deepEqual(fs.readFileSync(target),raw);
  assert(!fs.readdirSync(root).some(n=>n.endsWith('.tmp')));
  if(process.platform!=='win32')assert.equal(fs.statSync(target).mode&0o077,0);
});
test('local file selection refuses duplicate identity, changed file and extra directory entries',async t=>{
  const root=temp(t),folder=path.join(root,'originals');fs.mkdirSync(folder);
  const first=write(folder,'first.json',{a:1});
  const second=write(folder,'second.json',{b:2});
  const files=selectArtifactFiles({directory:folder});
  assert.equal(files.length,2);
  assert.equal(Buffer.from(await files[0].arrayBuffer()).toString(),fs.readFileSync(first.path,'utf8'));
  assert.throws(()=>selectArtifactFiles({paths:[first.path,first.path]}));
  const alias=path.join(root,'alias.json');fs.linkSync(first.path,alias);
  assert.throws(()=>selectArtifactFiles({paths:[first.path,alias]}));
  assert.throws(()=>selectArtifactFiles({paths:[first.path],directory:folder}));
  fs.writeFileSync(first.path,'{"changed":true}');
  await assert.rejects(()=>files[0].arrayBuffer());
  fs.mkdirSync(path.join(folder,'subfolder'));
  assert.throws(()=>selectArtifactFiles({directory:folder}));
  assert.throws(()=>readExactFile(second.path,1));
});
test('local artifact IO refuses symbolic links and never replaces an existing link',t=>{
  const root=temp(t),original=write(root,'original.json',{secret:'private'});
  const link=path.join(root,'link.json');
  try{fs.symlinkSync(original.path,link,'file');}
  catch(e){if(process.platform==='win32'&&['EPERM','EACCES'].includes(e.code)){t.skip('symlink privilege unavailable');return;}throw e;}
  assert.throws(()=>readExactFile(link));assert.throws(()=>writeNewJson(link,{changed:true}));
  assert.equal(read(original.path).secret,'private');
});
test('CLI archive preserves original pin lineage and explicit missing return',async t=>{
  const f=await fixture(t),target=path.join(f.root,'archive.json'),r=success(archiveArgs(f,target));
  assert.equal(r.result.original_grade_return_present,true);
  assert.equal(r.result.document_sha256,read(target).archive_sha256);
  assert.equal(r.result.file_sha256,sha(fs.readFileSync(target)));
  assert(!r.raw.includes(f.root));assert(!r.raw.includes('private_unit'));
  const restored=await audit.restoreArchiveDocument(read(target),r.result.document_sha256,true);
  assert.equal(s.canonical(restored),s.canonical(f.archive));
  const missing=path.join(f.root,'archive-without-return.json'),m=success(archiveArgs(f,missing,false));
  assert.equal(m.result.original_grade_return_present,false);
  assert.equal(read(missing).archive.returned,null);
  const raw=fs.readFileSync(target);
  refusal(archiveArgs(f,target));assert.deepEqual(fs.readFileSync(target),raw);
});
test('CLI archive refuses missing confirmation, wrong independent pins and ambiguous return selection',async t=>{
  const f=await fixture(t),target=path.join(f.root,'archive.json'),args=archiveArgs(f,target);
  refusal(args.filter(x=>x!=='--confirm-private-retention'));
  const wrong=args.slice();wrong[wrong.indexOf('--packet-pin')+1]=p(0);refusal(wrong);
  refusal([...args,'--confirm-no-return']);
  refusal(archiveArgs(f,target,false).filter(x=>x!=='--confirm-no-return'));
  refusal([...args,'--packet',f.files.packet.path]);
  assert.equal(fs.existsSync(target),false);
});
test('CLI inventory and coverage accept exact retained document population',async t=>{
  const f=await fixture(t),target=path.join(f.root,'rebuilt-inventory.json');
  const r=success(['inventory','--spec',f.files.inventorySpec.path,'--spec-file-pin',f.files.inventorySpec.pin,
    '--output',target,'--confirm-private-retention']);
  assert.equal(r.result.document_sha256,f.inventory.inventory_sha256);
  const full=success([...coverageArgs(f),'--artifact-dir',f.artifactDir]);
  assert.equal(full.result.expected_count,3);assert.equal(full.result.matched_count,3);
  assert.equal(full.result.all_declared_files_present,true);
  const partial=success([...coverageArgs(f),'--artifact',f.files.packet.path]);
  assert.equal(partial.result.missing_count,2);assert.equal(partial.result.all_declared_files_present,false);
  assert.equal(partial.result.missing.length,2);
  assert(!partial.raw.includes(f.root));assert(!partial.raw.includes('original-private-key.json'));
});
test('CLI coverage and assembly fail closed for unlisted, duplicate or missing selected artifacts',async t=>{
  const f=await fixture(t),target=path.join(f.root,'audit-checkpoint.json');
  refusal([...coverageArgs(f),'--artifact',f.files.packet.path,'--artifact',f.files.packet.path]);
  refusal([...coverageArgs(f),'--artifact',f.files.study.path]);
  refusal([...coverageArgs(f),'--artifact-dir',f.artifactDir,'--artifact',f.files.packet.path]);
  refusal(assembleArgs(f,target,false));assert.equal(fs.existsSync(target),false);
  const wrong=assembleArgs(f,target);wrong[wrong.indexOf('--study-pin')+1]=p(0);refusal(wrong);
  assert.equal(fs.existsSync(target),false);
});
test('CLI end-to-end checkpoint, audit, brief, remediation and independent verification match dashboard contracts',async t=>{
  const f=await fixture(t),cp=path.join(f.root,'audit-checkpoint.json'),assembled=success(assembleArgs(f,cp));
  const expected=await audit.auditStudy({...f.inputs,confirmed:true});
  assert.equal(assembled.result.audit_sha256,expected.audit_sha256);
  assert.equal(assembled.result.matched_document_count,3);
  assert.equal(assembled.result.approval_restored,false);
  const cpPin=assembled.result.document_sha256;
  const report=path.join(f.root,'audit.json');
  const r=success([...checkpointArgs('report',cp,cpPin),'--output',report,'--confirm-private-retention']);
  assert.equal(r.result.document_sha256,expected.audit_sha256);
  assert.equal(s.canonical(read(report)),s.canonical(expected));
  assert.equal(r.result.reviewed_attempt_count,1);
  assert.equal(r.result.reviewed_unique_grade_reconciled_count,1);
  assert.equal(r.result.reviewed_dual_custody_consistency_count,0);
  const brief=path.join(f.root,'brief.json');
  const b=success([...checkpointArgs('brief',cp,cpPin),'--output',brief,'--confirm-minimized-retention']);
  assert.equal(b.result.private_identifiers_included,false);
  assert.equal(b.result.document_sha256,(await audit.makeAuditBrief(f.inputs,true)).brief_sha256);
  const handoff=path.join(f.root,'remediation.json');
  const rem=success([...checkpointArgs('remediation',cp,cpPin),'--output',handoff,
    '--confirm-private-retention','--confirm-unassigned-dispositions']);
  const template=await remediation.remediationTemplate(f.inputs,true);
  assert.equal(rem.result.item_count,template.items.length);
  assert.equal(rem.result.issues_resolved_verified,false);
  for(const [doc,pin] of [[report,r.result.document_sha256],[brief,b.result.document_sha256],[handoff,rem.result.document_sha256]]){
    const checked=success([...checkpointArgs('verify',cp,cpPin),'--document',doc,'--document-pin',pin,'--confirm-local-review']);
    assert.equal(checked.result.exact_retained_document_recomputed,true);
  }
  refusal([...checkpointArgs('verify',cp,cpPin),'--document',report,'--document-pin',p(0),'--confirm-local-review']);
  const changed=read(report);changed.deployment_authorized=true;
  fs.writeFileSync(report,JSON.stringify(changed));
  refusal([...checkpointArgs('verify',cp,cpPin),'--document',report,'--document-pin',r.result.document_sha256,'--confirm-local-review']);
});
test('CLI private remediation disposition file requires exact byte pin and retains declared limitations',async t=>{
  const f=await fixture(t),cp=path.join(f.root,'audit-checkpoint.json'),assembled=success(assembleArgs(f,cp));
  const template=await remediation.remediationTemplate(f.inputs,true);
  const rows=template.dispositions.map((r,i)=>i===0?{...r,disposition:'independently_reviewed',owner_id:'review_owner',review_record_sha256:p(1)}:r);
  const original=write(f.root,'dispositions.json',{dispositions:rows}),target=path.join(f.root,'remediation.json');
  const args=[...checkpointArgs('remediation',cp,assembled.result.document_sha256),'--output',target,
    '--confirm-private-retention','--dispositions',original.path,'--dispositions-file-pin',original.pin];
  refusal([...args,'--confirm-unassigned-dispositions']);
  assert.equal(fs.existsSync(target),false);
  const r=success(args);assert.equal(r.result.issues_resolved_verified,false);
  assert.equal(read(target).summary.disposition_counts.independently_reviewed,1);
  assert.equal(read(target).deployment_authorized,false);
});
test('CLI help is local and invalid command options are refused',()=>{
  const help=invoke(['--help']);
  assert.equal(help.status,0);assert.match(help.stdout,/OWG local implementation delivery evidence audit/);
  refusal(['unknown']);refusal(['report','--checkpoint','private.json']);
  refusal(['coverage','--inventory','private.json','--inventory-pin',p(0),'--confirm-local-review','--unexpected']);
});
