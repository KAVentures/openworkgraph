#!/usr/bin/env node
/* Customer-operated local prospective delivery evidence audit.
 * Reuses the dashboard validators. No provider/agent runtime, server calls,
 * credentials, database writes, automatic grade application or approval.
 */
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {webcrypto} from 'node:crypto';
import * as study from '../dashboard/implementation_delivery_study.js';
import * as session from '../dashboard/implementation_delivery_session.js';
import * as review from '../dashboard/implementation_delivery_acceptance.js';
import * as audit from '../dashboard/implementation_delivery_audit.js';
import * as intake from '../dashboard/implementation_delivery_audit_intake.js';
import * as remediation from '../dashboard/implementation_delivery_remediation.js';
import {readOriginalJson,selectArtifactFiles,writeNewJson,checkPin,MAX_BYTES} from './lib/owg_private_artifact_io.mjs';

if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});
const {requireValue:need,exact}=study;
const MAX_INVENTORY=512*1024;
const PRIVATE='confirm-private-retention';
const MINIMIZED='confirm-minimized-retention';
const LOCAL='confirm-local-review';
const INPUTS=['study','study-pin','inventory','inventory-pin'];
const FILE_SELECTION=['artifact','artifact-dir'];
const CHECKPOINT=['checkpoint','checkpoint-pin'];
const ORIGINAL_ARCHIVE=['packet','packet-pin','key','key-pin'];
const STATUS=Object.freeze({
  archive:'private_review_archive_created',
  inventory:'private_pin_inventory_created',
  coverage:'declared_file_coverage_checked',
  assemble:'private_audit_checkpoint_created',
  report:'private_whole_study_audit_created',
  brief:'minimized_management_brief_created',
  remediation:'private_remediation_handoff_created',
  verify:'exact_retained_artifact_recomputed'
});
const FLAGS=new Set([PRIVATE,MINIMIZED,LOCAL,'confirm-no-return','confirm-unassigned-dispositions']);
const HELP=[
  'OWG local implementation delivery evidence audit',
  '',
  'archive      Original packet + private mapping + optional original grade return -> private archive.',
  'inventory    Explicit private pin-list JSON -> independently pinned inventory.',
  'coverage     Inspect exact listed local JSON file coverage; no output required.',
  'assemble     Frozen study + original pin inventory + local files -> private audit checkpoint.',
  'report       Private audit checkpoint -> full private whole-study audit.',
  'brief        Private audit checkpoint -> minimized management brief.',
  'remediation  Private audit checkpoint -> complete declared follow-up handoff.',
  'verify       Recompute report, brief or remediation against original checkpoint.',
  '',
  'Every command requires explicit confirmation and independently retained pins.',
  'Output files must be new .json files in a canonical local directory.',
  'Use --artifact repeatedly or --artifact-dir for one dedicated JSON directory.',
  'Only a minimized status/hash summary is printed, never contents or paths.',
  'See docs/IMPLEMENTATION_DELIVERY_WHOLE_STUDY_AUDIT.md for complete examples.'
].join('\n');

function parse(argv,allowed,required,repeated=[]){
  need(Array.isArray(argv)&&argv.length<=2100,'Invalid local argument inventory.');
  const permit=new Set(allowed),repeat=new Set(repeated),result=Object.create(null);
  for(let i=0;i<argv.length;i++){
    const token=argv[i];
    need(typeof token==='string'&&token.startsWith('--')&&token.length>2,'Use explicit named command options.');
    const key=token.slice(2);
    need(permit.has(key),'Unexpected command option.');
    if(FLAGS.has(key)){
      need(!Object.hasOwn(result,key),'Duplicate confirmation option.');
      result[key]=true;continue;
    }
    const value=argv[++i];
    need(typeof value==='string'&&value.length>0&&!value.startsWith('--')&&value.length<=4096,'Missing explicit option value.');
    if(repeat.has(key)){
      if(!Object.hasOwn(result,key))result[key]=[];
      result[key].push(value);
    }else{
      need(!Object.hasOwn(result,key),'Duplicate command option.');
      result[key]=value;
    }
  }
  for(const key of required)need(Object.hasOwn(result,key),'Missing required command option.');
  for(const [key,value] of Object.entries(result)){
    if(key.endsWith('-pin'))checkPin(value);
  }
  return result;
}
function requirePair(args,field,pinField){
  need(Object.hasOwn(args,field)===Object.hasOwn(args,pinField),'Supply original document and independent retained pin together.');
}
function artifactSelection(args){
  return selectArtifactFiles({paths:args.artifact||[],directory:args['artifact-dir']||null});
}
function baseResult(mode){
  return {status:STATUS[mode],source_reads_performed:false,external_model_invoked:false,
    grade_changed:false,reviewer_identity_verified:false,source_outcome_verified:false,
    deployment_authorized:false,execution_authorized:false,external_sharing_authorized:false};
}
function publish(mode,args,document,canonicalPin,details={}){
  const written=writeNewJson(args.output,document);
  return {...baseResult(mode),document_sha256:canonicalPin,...written,...details};
}
async function archiveMode(args){
  requirePair(args,'returned','return-pin');
  const hasReturn=Object.hasOwn(args,'returned');
  need(hasReturn!==Object.hasOwn(args,'confirm-no-return'),'Either supply the exact original independent grade return or explicitly confirm its absence.');
  const packet=readOriginalJson(args.packet).document,key=readOriginalJson(args.key).document;
  await review.inspectPacket(packet,args['packet-pin']);await review.inspectKey(key,args['key-pin']);
  const returned=hasReturn?readOriginalJson(args.returned).document:null;
  const original={packet,packet_pin:args['packet-pin'],key,key_pin:args['key-pin'],
    returned,return_pin:hasReturn?args['return-pin']:null};
  const document=await audit.makeArchiveDocument(original,true);
  return publish('archive',args,document,document.archive_sha256,{
    packet_sha256:original.packet_pin,private_mapping_included:true,
    item_count:packet.items.length,original_grade_return_present:hasReturn});
}
async function inventoryMode(args){
  const original=readOriginalJson(args.spec,MAX_INVENTORY,args['spec-file-pin']);
  const document=await intake.makeInventory(original.document,true);
  return publish('inventory',args,document,document.inventory_sha256,{
    archive_count:document.archives.length,custody_count:document.custody.length,
    original_spec_file_sha256:original.file_sha256});
}
async function loadInventory(args){
  const original=readOriginalJson(args.inventory,MAX_INVENTORY);
  return intake.inspectInventory(original.document,args['inventory-pin']);
}
async function coverageMode(args){
  const inventory=await loadInventory(args),files=artifactSelection(args);
  const result=await intake.inspectFileCoverage(inventory,args['inventory-pin'],files);
  return {...baseResult('coverage'),inventory_sha256:args['inventory-pin'],
    expected_count:result.expected_count,matched_count:result.matched_count,
    missing_count:result.missing_count,all_declared_files_present:result.all_documents_present,
    missing:result.rows.filter(r=>r.status==='missing_document').map(r=>({pin:r.pin,type:r.type})),
    actual_study_population_complete_verified:false};
}
async function assembleMode(args){
  const original=readOriginalJson(args.study),inventory=await loadInventory(args),files=artifactSelection(args);
  const studyCheckpoint=original.document;
  const restored=await session.restore(studyCheckpoint,args['study-pin'],true);
  need(restored.derived.stage==='report','Freeze the original delivery ledger before assembling an audit.');
  const assembled=await intake.assembleAuditInputs(inventory,args['inventory-pin'],files,true);
  const inputs={studyCheckpoint,studyCheckpointPin:args['study-pin'],archives:assembled.archives,custody:assembled.custody};
  const checkpoint=await audit.makeAuditCheckpoint(inputs,true);
  return publish('assemble',args,checkpoint,checkpoint.checkpoint_sha256,{
    audit_sha256:checkpoint.audit_sha256,study_checkpoint_sha256:args['study-pin'],
    inventory_sha256:args['inventory-pin'],archive_count:assembled.archives.length,
    custody_count:assembled.custody.length,matched_document_count:assembled.matched_document_count,
    approval_restored:false});
}
async function loadAudit(args){
  const checkpoint=readOriginalJson(args.checkpoint).document;
  return audit.restoreAuditCheckpoint(checkpoint,args['checkpoint-pin'],true);
}
async function reportMode(args){
  const {audit:document}=await loadAudit(args);
  return publish('report',args,document,document.audit_sha256,{
    existing_declared_pilot_decision:document.existing_declared_pilot_decision,
    audit_status:document.audit_status,reviewed_attempt_count:document.totals.attempts.reviewed_attempt_count,
    reviewed_unique_grade_reconciled_count:document.totals.attempts.reviewed_unique_grade_reconciled_count,
    reviewed_dual_custody_consistency_count:document.totals.attempts.reviewed_dual_custody_consistency_count,
    original_delivery_report_modified:false});
}
async function briefMode(args){
  const {inputs}=await loadAudit(args);
  const document=await audit.makeAuditBrief(inputs,true);
  return publish('brief',args,document,document.brief_sha256,{
    audit_sha256:document.audit_sha256,audit_status:document.audit_status,
    private_identifiers_included:false,private_truth_included:false,commercial_sensitivity_remains:true});
}
async function remediationMode(args){
  requirePair(args,'dispositions','dispositions-file-pin');
  const has=Object.hasOwn(args,'dispositions');
  need(has!==Object.hasOwn(args,'confirm-unassigned-dispositions'),'Select an exact retained disposition file or explicitly start all follow-up items unassigned.');
  const {inputs}=await loadAudit(args);
  let rows;
  if(has){
    const raw=readOriginalJson(args.dispositions,MAX_BYTES,args['dispositions-file-pin']).document;
    exact(raw,['dispositions'],'private declared remediation disposition file');
    rows=raw.dispositions;
  }else rows=(await remediation.remediationTemplate(inputs,true)).dispositions;
  const document=await remediation.makeRemediation(inputs,rows,true);
  return publish('remediation',args,document,document.remediation_sha256,{
    audit_sha256:document.audit_sha256,item_count:document.summary.item_count,
    urgent_open_count:document.summary.urgent_open_count,issues_resolved_verified:false});
}
async function verifyMode(args){
  const {inputs}=await loadAudit(args),original=readOriginalJson(args.document).document;
  const expected=args['document-pin'];
  let kind;
  if(original?.format===audit.AUDIT){
    await audit.verifyAudit(original,expected,inputs);kind='private_whole_study_audit';
  }else if(original?.format===audit.BRIEF){
    await audit.verifyAuditBrief(original,expected,inputs);kind='minimized_management_brief';
  }else if(original?.format===remediation.FORMAT){
    await remediation.verifyRemediation(original,expected,inputs);kind='private_remediation_handoff';
  }else throw Error('Unsupported retained audit document format.');
  return {...baseResult('verify'),document_kind:kind,document_sha256:expected,
    audit_checkpoint_sha256:args['checkpoint-pin'],exact_retained_document_recomputed:true};
}
export async function execute(argv){
  const [mode,...rest]=argv;
  if(mode==='archive'){
    const required=[...ORIGINAL_ARCHIVE,'output',PRIVATE];
    return archiveMode(parse(rest,[...required,'returned','return-pin','confirm-no-return'],required));
  }
  if(mode==='inventory'){
    const required=['spec','spec-file-pin','output',PRIVATE];
    return inventoryMode(parse(rest,required,required));
  }
  if(mode==='coverage'){
    const required=['inventory','inventory-pin',LOCAL];
    return coverageMode(parse(rest,[...required,...FILE_SELECTION],required,['artifact']));
  }
  if(mode==='assemble'){
    const required=[...INPUTS,'output',PRIVATE];
    return assembleMode(parse(rest,[...required,...FILE_SELECTION],required,['artifact']));
  }
  if(mode==='report'){
    const required=[...CHECKPOINT,'output',PRIVATE];
    return reportMode(parse(rest,required,required));
  }
  if(mode==='brief'){
    const required=[...CHECKPOINT,'output',MINIMIZED];
    return briefMode(parse(rest,required,required));
  }
  if(mode==='remediation'){
    const required=[...CHECKPOINT,'output',PRIVATE];
    return remediationMode(parse(rest,[...required,'dispositions','dispositions-file-pin','confirm-unassigned-dispositions'],required));
  }
  if(mode==='verify'){
    const required=[...CHECKPOINT,'document','document-pin',LOCAL];
    return verifyMode(parse(rest,required,required));
  }
  throw Error('Use an explicitly supported local audit command.');
}
export async function main(argv,{stdout=x=>process.stdout.write(x+'\n'),stderr=x=>process.stderr.write(x+'\n')}={}){
  if(argv.length===1&&argv[0]==='--help'){
    stdout(HELP);return 0;
  }
  try{
    const result=await execute(argv);
    stdout(JSON.stringify(result,null,2));return 0;
  }catch(_){
    stderr('OWG local delivery audit refused. Check explicit confirmation, independent retained pins, exact original documents, bounded file selection and new output location. No grade or deployment authorization was changed.');
    return 2;
  }
}
if(process.argv[1]&&pathToFileURL(path.resolve(process.argv[1])).href===import.meta.url){
  process.exitCode=await main(process.argv.slice(2));
}
