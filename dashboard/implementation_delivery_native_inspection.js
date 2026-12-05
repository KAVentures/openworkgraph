/* Independent local review of a native client observation.
 *
 * The collector's shared synchronous contract is the sole authority for the
 * interpretation of hook observations. WebCrypto precomputes the exact hash
 * inputs required by that contract, then reruns it. No provider data endpoint,
 * new grading store, or permission grant is introduced.
 */
import {createObserver} from './implementation_delivery_native_contract.js';
import {inspectBundleShape,MAX_BUNDLE_BYTES} from './implementation_delivery_native_bundle.js';
import {canonical,requireValue as need,exact,pin,ident,seal,verify} from './implementation_delivery_study.js';
import {parseStrictJson} from './implementation_delivery_operator.js';
import {inspectPacket} from './implementation_delivery_acceptance.js';

export const FORMAT='openworkgraph.native-client-independent-inspection.v1';
export const MAX_EVENT_FILES=2000;
const MAX_EVENT_BYTES=64*1024;
const MAX_PLAN_BYTES=64*1024;
const MAX_DOCUMENT_BYTES=8*1024*1024;
const MAX_TOTAL_EVENT_BYTES=12*1024*1024;
const MAX_TASK_BYTES=128*1024;
const MAX_BATCH=32;
const MAX_HASH_ROUNDS=4;
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
const HEX=/^[a-f0-9]{64}$/;
const encoder=new TextEncoder();
const ORIGINALS=Object.freeze(['setup','skill','task','policy','output']);
export const ORIGINAL_FIELDS=ORIGINALS;
const ORIGINAL_LIMITS={setup:MAX_DOCUMENT_BYTES,skill:MAX_DOCUMENT_BYTES,task:MAX_TASK_BYTES,policy:MAX_DOCUMENT_BYTES,output:MAX_DOCUMENT_BYTES};
const DISPOSITIONS=['exact_bytes_match','not_supplied','no_retained_pin'];
const STATUSES=['consistent_retained_observations','incomplete_observation','observed_deviations'];

async function hashBytes(bytes){
  const hash=await crypto.subtle.digest('SHA-256',bytes);
  return Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
}
async function hashText(text){
  return hashBytes(encoder.encode(text));
}
function body(row,key){
  need(row&&typeof row==='object'&&!Array.isArray(row),'Expected a pinned JSON object.');
  return Object.fromEntries(Object.entries(row).filter(([k])=>k!==key));
}
function verifyExpected(value,expected,label){
  pin(expected,label);
  need(value===expected,'Exact '+label+' differs from the independently retained pin.');
}
function compare(a,b){
  return a<b?-1:a>b?1:0;
}
async function boundedBytes(file,max){
  need(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=max&&typeof file.arrayBuffer==='function','Choose a nonempty local file within its byte budget.');
  const raw=await file.arrayBuffer();
  need(raw.byteLength===file.size,'Local file changed during read.');
  return raw;
}
function decode(raw){
  try{
    return new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw);
  }catch(_){
    throw Error('Invalid UTF-8 in local observation JSON.');
  }
}
function parse(raw){
  try{return parseStrictJson(decode(raw));}
  catch(_){throw Error('Invalid or ambiguous local observation JSON.');}
}
async function readJson(file,max){
  const raw=await boundedBytes(file,max);
  const [sha,value]=await Promise.all([hashBytes(raw),Promise.resolve().then(()=>parse(raw))]);
  return {sha,value,bytes:raw.byteLength};
}
async function readOriginal(file,max,withJson=false){
  if(file===null||file===undefined)return null;
  const raw=await boundedBytes(file,max);
  return {sha:await hashBytes(raw),bytes:raw.byteLength,...(withJson?{value:parse(raw)}:{})};
}
function normalizedNames(files){
  need(Array.isArray(files)&&files.length<=MAX_EVENT_FILES,'Select at most 2,000 event files.');
  let bytes=0;
  const seen=new Set();
  for(const f of files){
    need(f&&typeof f.name==='string'&&f.name.endsWith('.json')&&UUID.test(f.name.slice(0,-5)),'Select original UUID-named event JSON files only.');
    need(!seen.has(f.name),'Duplicate event filename.');
    seen.add(f.name);
    need(Number.isSafeInteger(f.size)&&f.size>0&&f.size<=MAX_EVENT_BYTES,'Invalid local event file size.');
    bytes+=f.size;
    need(bytes<=MAX_TOTAL_EVENT_BYTES,'Total event file byte budget exceeded.');
  }
  return files.slice().sort((a,b)=>compare(a.name,b.name));
}
async function readEvents(files){
  const names=normalizedNames(files),rows=[];
  for(let i=0;i<names.length;i+=MAX_BATCH){
    const part=await Promise.all(names.slice(i,i+MAX_BATCH).map(async f=>{
      const r=await readJson(f,MAX_EVENT_BYTES);
      need(r.value?.event_id===f.name.slice(0,-5),'Event filename does not match its event identity.');
      return r;
    }));
    rows.push(...part);
  }
  return rows;
}
function observationOrder(a,b){
  return a.observed_at_ms-b.observed_at_ms||compare(a.event_id,b.event_id);
}
function sortedInventory(events){
  return events.slice().sort(observationOrder).map(e=>[e.event_id,e.event_sha256]);
}

/*
 * Hash callbacks must be synchronous because the collector is also used in
 * the Node CLI. Precompute only the exact canonical inputs known in advance.
 * The bounded retry covers the final sealed report and no arbitrary input.
 * A thrown cache miss aborts the contract immediately; invalid inputs cannot
 * be turned into successful verification by the retry path.
 */
export async function recomputeObservation({plan,planPin,events,saved,reviewPin,setup=null}){
  pin(planPin,'native observation plan pin');pin(reviewPin,'native review pin');
  need(Array.isArray(events)&&events.length<=MAX_EVENT_FILES,'Observation inventory exceeds event budget.');
  need(saved?.review_sha256===reviewPin,'Native observation review pin differs.');
  const cache=new Map(),initial=new Set();
  const add=value=>initial.add(canonical(value));
  add(body(plan,'plan_sha256'));
  add(body(saved,'review_sha256'));
  if(setup!==null)add(body(setup,'receipt_sha256'));
  for(const event of events)add(body(event,'event_sha256'));
  // Validate these cheap sorting keys before constructing a hash input.
  for(const e of events){
    need(e&&typeof e.event_id==='string'&&UUID.test(e.event_id)&&Number.isSafeInteger(e.observed_at_ms),'Invalid observation sorting fields.');
    pin(e.event_sha256,'event pin');
  }
  add(sortedInventory(events));
  const pending=[...initial];
  let total=0;
  for(let i=0;i<pending.length;i+=MAX_BATCH){
    const slice=pending.slice(i,i+MAX_BATCH);
    for(const text of slice){
      total+=encoder.encode(text).byteLength;
      need(total<=32*1024*1024,'Observation digest inputs exceed budget.');
    }
    await Promise.all(slice.map(async text=>cache.set(text,await hashText(text))));
  }
  class HashMiss extends Error{
    constructor(text){super('Missing precomputed hash.');this.text=text;}
  }
  const obs=createObserver(text=>{
    if(!cache.has(text))throw new HashMiss(text);
    return cache.get(text);
  });
  for(let round=0;round<MAX_HASH_ROUNDS;round++){
    try{
      obs.inspectPlan(plan,planPin);
      if(setup!==null){
        const name=obs.inspectSetup(setup,plan.setup_receipt_sha256);
        need(name===plan.skill_name&&setup.skill_sha256===plan.skill_sha256&&
          setup.package_sha256===plan.package_sha256&&setup.packet_sha256===plan.packet_sha256&&
          setup.proposal_sha256===plan.proposal_sha256,'Setup lineage differs from the retained native observation plan.');
      }
      const result=obs.review(plan,planPin,events,saved.final);
      need(result.review_sha256===reviewPin&&obs.canonical(result)===obs.canonical(saved),'Native observation inventory or review does not recompute.');
      return result;
    }catch(error){
      if(!(error instanceof HashMiss))throw error;
      const bytes=encoder.encode(error.text);
      total+=bytes.byteLength;
      need(total<=32*1024*1024,'Observation digest inputs exceed budget.');
      cache.set(error.text,await hashBytes(bytes));
    }
  }
  throw Error('Native observation recomputation exceeded its bounded hash rounds.');
}

function expectedOriginals(plan,result){
  return {setup:plan.setup_file_sha256,skill:plan.skill_sha256,task:plan.task_sha256,
    policy:plan.policy_record_sha256,output:result.final.output_file_sha256};
}
function checkOriginal(key,expected,actual){
  if(expected===null){
    need(actual===null,'An original file was selected for an artifact with no retained pin.');
    return {artifact:key,status:'no_retained_pin',sha256:null,bytes:null};
  }
  pin(expected,'original artifact pin');
  if(actual===null)return {artifact:key,status:'not_supplied',sha256:expected,bytes:null};
  verifyExpected(actual.sha,expected,key+' original bytes');
  return {artifact:key,status:'exact_bytes_match',sha256:expected,bytes:actual.bytes};
}
function inspectionBody({planPin,reviewPin,reviewFileSha,plan,result,originals}){
  return {
    observation_plan_sha256:planPin,observation_review_sha256:reviewPin,
    invocation_artifact_file_sha256:reviewFileSha,package_sha256:plan.package_sha256,
    skill_sha256:plan.skill_sha256,event_inventory_sha256:result.event_inventory_sha256,
    event_count:result.event_count,observation_status:result.status,
    matching_project_command_expansions:result.matching_project_command_expansions,
    distinct_observed_sessions:result.distinct_observed_sessions,
    event_counts:result.event_counts,tool_call_counts:result.tool_call_counts,
    coverage_gaps:result.coverage_gaps,observed_deviations:result.observed_deviations,
    exact_output_bytes_match_observed_stop:result.exact_output_bytes_match_observed_stop,
    original_artifacts:originals,
    all_original_artifacts_matched:originals.every(a=>a.status==='exact_bytes_match'),
    retained_inventory_recomputed:true,
    origin_verified:false,complete_observation_verified:false,
    independent_reviewer_identity_verified:false,blinding_verified:false,
    skill_invocation_verified:false,client_permissions_verified:false,
    business_outcome_verified:false,deployment_verified:false,
    execution_authorized:false,external_sharing_authorized:false
  };
}
export async function inspectLocalObservation(spec){
  exact(spec,['planFile','planPin','reviewFile','reviewPin','reviewFilePin','eventFiles','originalFiles','confirmed'],'local native observation inspection');
  need(spec.confirmed===true,'Explicit local inspection confirmation required.');
  pin(spec.planPin,'native plan pin');pin(spec.reviewPin,'native review pin');pin(spec.reviewFilePin,'invocation file pin');
  exact(spec.originalFiles,ORIGINALS,'original file selection');
  // Validate the aggregate file count/budget before reading any event file.
  normalizedNames(spec.eventFiles);
  const plan=await readJson(spec.planFile,MAX_PLAN_BYTES);
  const review=await readJson(spec.reviewFile,MAX_DOCUMENT_BYTES);
  verifyExpected(review.sha,spec.reviewFilePin,'invocation file bytes');
  const originals={};
  for(const key of ORIGINALS){
    originals[key]=await readOriginal(spec.originalFiles[key],ORIGINAL_LIMITS[key],key==='setup');
  }
  const events=await readEvents(spec.eventFiles);
  const result=await recomputeObservation({plan:plan.value,planPin:spec.planPin,
    events:events.map(e=>e.value),saved:review.value,reviewPin:spec.reviewPin,
    setup:originals.setup?.value??null});
  const expected=expectedOriginals(plan.value,result);
  const checked=ORIGINALS.map(k=>checkOriginal(k,expected[k],originals[k]));
  return seal(FORMAT,inspectionBody({planPin:spec.planPin,reviewPin:spec.reviewPin,
    reviewFileSha:review.sha,plan:plan.value,result,originals:checked}),'inspection_sha256');
}


/* A minimized portable envelope avoids requiring a reviewer to select
 * hundreds of individual event files. All original acceptance pins are
 * still independently supplied and checked, including the review file pin.
 */
function virtualFile(name,text){
  const bytes=encoder.encode(text);
  return {name,size:bytes.byteLength,arrayBuffer:async()=>bytes.slice().buffer};
}
export async function inspectPortableObservation(spec){
  exact(spec,['bundleFile','bundlePin','planPin','reviewPin','reviewFilePin','originalFiles','confirmed'],'portable native observation inspection');
  need(spec.confirmed===true,'Explicit local inspection confirmation required.');
  pin(spec.bundlePin,'native observation bundle pin');
  const raw=await readJson(spec.bundleFile,MAX_BUNDLE_BYTES);
  const bundle=raw.value;
  need(bundle?.bundle_sha256===spec.bundlePin,'Native observation bundle pin differs.');
  const shaped=inspectBundleShape(canonical,parseStrictJson,bundle);
  verifyExpected(await hashText(canonical(shaped.body)),spec.bundlePin,'native observation bundle');
  verifyExpected(bundle.plan_sha256,spec.planPin,'native plan');
  verifyExpected(bundle.review_sha256,spec.reviewPin,'native review');
  verifyExpected(bundle.review_file_sha256,spec.reviewFilePin,'invocation file bytes');
  // No plan or event field in the bundle is trusted until the existing
  // single-file inspection validates every original event and recomputes
  // the complete retained inventory. The original review bytes are exact.
  const result=await inspectLocalObservation({
    planFile:virtualFile('plan.json',canonical(bundle.plan)+'\n'),planPin:spec.planPin,
    reviewFile:virtualFile('review.json',bundle.review_json),reviewPin:spec.reviewPin,
    reviewFilePin:spec.reviewFilePin,
    eventFiles:bundle.events.map(e=>virtualFile(e.event_id+'.json',canonical(e)+'\n')),
    originalFiles:spec.originalFiles,confirmed:true
  });
  return {inspection:result,bundle_sha256:spec.bundlePin,bundle_file_sha256:raw.sha};
}

const INSPECTION_FIELDS=[
  'format','observation_plan_sha256','observation_review_sha256','invocation_artifact_file_sha256',
  'package_sha256','skill_sha256','event_inventory_sha256','event_count','observation_status',
  'matching_project_command_expansions','distinct_observed_sessions','event_counts','tool_call_counts',
  'coverage_gaps','observed_deviations','exact_output_bytes_match_observed_stop','original_artifacts',
  'all_original_artifacts_matched','retained_inventory_recomputed','origin_verified',
  'complete_observation_verified','independent_reviewer_identity_verified','blinding_verified',
  'skill_invocation_verified','client_permissions_verified','business_outcome_verified','deployment_verified',
  'execution_authorized','external_sharing_authorized','inspection_sha256'
];
const AUTHORITY_FIELDS=['origin_verified','complete_observation_verified','independent_reviewer_identity_verified',
  'blinding_verified','skill_invocation_verified','client_permissions_verified','business_outcome_verified',
  'deployment_verified','execution_authorized','external_sharing_authorized'];
const obsTypes=createObserver(()=>{throw Error('Unexpected hash.');}).TYPES;
function count(value){
  need(Number.isSafeInteger(value)&&value>=0&&value<=MAX_EVENT_FILES,'Invalid observation count.');
  return value;
}
function gapCodes(rows){
  need(Array.isArray(rows)&&rows.length<=100&&new Set(rows).size===rows.length&&
    rows.every(x=>typeof x==='string'&&/^[a-z][a-z0-9_]{0,100}$/.test(x))&&
    canonical(rows)===canonical(rows.slice().sort()),'Invalid observation issue codes.');
}
export async function inspectInspection(receipt,expected){
  await verify(receipt,expected,FORMAT,'inspection_sha256');
  exact(receipt,INSPECTION_FIELDS,'native observation inspection receipt');
  for(const k of INSPECTION_FIELDS.filter(k=>k.endsWith('_sha256')))pin(receipt[k],k);
  need(AUTHORITY_FIELDS.every(k=>receipt[k]===false)&&receipt.retained_inventory_recomputed===true,'Unexpected inspection authority.');
  need(STATUSES.includes(receipt.observation_status),'Invalid observation status.');
  count(receipt.event_count);count(receipt.matching_project_command_expansions);count(receipt.distinct_observed_sessions);
  exact(receipt.event_counts,obsTypes,'observation counts');
  need(Object.values(receipt.event_counts).reduce((n,v)=>n+count(v),0)===receipt.event_count,'Event counts do not sum to the inventory.');
  need(receipt.matching_project_command_expansions<=receipt.event_counts.UserPromptExpansion&&receipt.distinct_observed_sessions<=receipt.event_count,'Invalid session or command count.');
  exact(receipt.tool_call_counts,['linked_calls','paired_success_signals','failure_signals','unresolved_calls'],'tool lifecycle counts');
  const calls=receipt.tool_call_counts;
  for(const v of Object.values(calls))count(v);
  need(calls.paired_success_signals+calls.unresolved_calls<=calls.linked_calls&&calls.failure_signals<=calls.linked_calls&&calls.linked_calls<=receipt.event_count,'Invalid linked tool counts.');
  gapCodes(receipt.coverage_gaps);gapCodes(receipt.observed_deviations);
  need(receipt.observation_status===(receipt.observed_deviations.length?'observed_deviations':
    receipt.coverage_gaps.length?'incomplete_observation':'consistent_retained_observations'),'Observation status differs from retained issues.');
  need(typeof receipt.exact_output_bytes_match_observed_stop==='boolean','Invalid output match indicator.');
  need(Array.isArray(receipt.original_artifacts)&&receipt.original_artifacts.length===ORIGINALS.length,'Invalid original artifact inventory.');
  for(let i=0;i<ORIGINALS.length;i++){
    const row=receipt.original_artifacts[i];
    exact(row,['artifact','status','sha256','bytes'],'original artifact inspection');
    need(row.artifact===ORIGINALS[i]&&DISPOSITIONS.includes(row.status),'Invalid original artifact disposition.');
    if(row.status==='no_retained_pin'){
      need(row.artifact==='output'&&row.sha256===null&&row.bytes===null,'Only output can lack a retained pin.');
    }else{
      pin(row.sha256,'original file pin');
      if(row.status==='exact_bytes_match')need(Number.isSafeInteger(row.bytes)&&row.bytes>0&&row.bytes<=ORIGINAL_LIMITS[row.artifact],'Invalid original file byte count.');
      else need(row.bytes===null,'Unknown byte count must remain unknown.');
    }
  }
  need(receipt.original_artifacts[1].sha256===receipt.skill_sha256,'Skill lineage differs from original artifact pin.');
  need(receipt.all_original_artifacts_matched===receipt.original_artifacts.every(a=>a.status==='exact_bytes_match'),'Original artifact coverage differs.');
  return receipt;
}

export const BINDING='openworkgraph.native-client-acceptance-inspection-binding.v1';
const BIND_FIELDS=['format','packet_sha256','blind_id','inspection_sha256',
  'invocation_artifact_file_sha256','skill_sha256','client_setup_sha256','output_sha256',
  'all_acceptance_invocation_artifacts_matched','observation_status',
  'retained_inventory_recomputed','blindness_guaranteed','automatic_grade_performed',
  'business_outcome_verified','execution_authorized','external_sharing_authorized','binding_sha256'];

export async function bindAcceptanceInspection({receipt,receiptPin,packet,packetPin,blindId,confirmed}){
  need(confirmed===true,'Explicit evidence custodian confirmation required.');
  await inspectInspection(receipt,receiptPin);
  await inspectPacket(packet,packetPin);
  ident(blindId,'blind item ID');
  const item=packet.items.find(i=>i.blind_id===blindId);
  need(item,'Selected blind item not present in the exact packet.');
  const originals=new Map(receipt.original_artifacts.map(a=>[a.artifact,a]));
  const setup=originals.get('setup'),skill=originals.get('skill'),output=originals.get('output');
  verifyExpected(receipt.invocation_artifact_file_sha256,item.artifact_pins.invocation_sha256,'acceptance invocation artifact');
  verifyExpected(skill.sha256,item.artifact_pins.skill_sha256,'acceptance skill');
  verifyExpected(setup.sha256,item.artifact_pins.client_setup_sha256,'acceptance client setup');
  // A missing retained output cannot be substituted with an unrelated file.
  need(output.sha256!==null,'No retained output pin is available for this acceptance item.');
  verifyExpected(output.sha256,item.artifact_pins.output_sha256,'acceptance output');
  return seal(BINDING,{
    packet_sha256:packetPin,blind_id:blindId,inspection_sha256:receiptPin,
    invocation_artifact_file_sha256:receipt.invocation_artifact_file_sha256,skill_sha256:skill.sha256,
    client_setup_sha256:setup.sha256,output_sha256:output.sha256,
    all_acceptance_invocation_artifacts_matched:[setup,skill,output].every(a=>a.status==='exact_bytes_match'),
    observation_status:receipt.observation_status,retained_inventory_recomputed:true,
    blindness_guaranteed:false,automatic_grade_performed:false,business_outcome_verified:false,
    execution_authorized:false,external_sharing_authorized:false
  },'binding_sha256');
}
export async function inspectBinding(binding,bindingPin,receipt,receiptPin,packet,packetPin){
  await verify(binding,bindingPin,BINDING,'binding_sha256');
  exact(binding,BIND_FIELDS,'acceptance inspection binding');
  const result=await bindAcceptanceInspection({receipt,receiptPin,packet,packetPin,blindId:binding.blind_id,confirmed:true});
  need(canonical(result)===canonical(binding),'Acceptance binding differs from the original item and inspection.');
  return binding;
}
