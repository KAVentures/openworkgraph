/* Exact measurement inventory exports and offline frozen-ledger inspection.
 *
 * The existing ledger remains the authority for declared accounting scope and
 * the existing report remains unchanged. This module verifies original byte
 * pins and structural coverage of the retained rows, never actual time
 * worked, billing truth, causality, source authenticity or completeness.
 */
import * as s from './implementation_delivery_study.js';
import * as e from './implementation_delivery_execution.js';
import * as session from './implementation_delivery_session.js';
import {parseStrictJson} from './implementation_delivery_operator.js';

export const INVENTORY='openworkgraph.implementation-delivery-measurement-inventory.v1';
export const REPORT='openworkgraph.implementation-delivery-measurement-inspection.v1';
export const KINDS=Object.freeze(['attempt','labor','nonlabor','shared_nonlabor']);
const CELL_KINDS=KINDS.slice(0,3);
const BASES=['billed','allocated','estimated','declared_zero'];
const SPEC_FIELDS=['delivery','coverage','labor','nonlabor','shared_nonlabor','shared_coverage'];
const COVERAGE=Object.freeze({
  attempt:['attempt_inventory_complete_declared','attempt_inventory_sha256'],
  labor:['labor_complete_declared','labor_inventory_sha256'],
  nonlabor:['nonlabor_complete_declared','nonlabor_inventory_sha256'],
  shared_nonlabor:['complete_declared','inventory_sha256']
});
const MAX_FILES=1000,MAX_TOTAL_BYTES=32*1024*1024,MAX_FILE_BYTES=8*1024*1024,MAX_REPORT_BYTES=16*1024*1024;
const STATUS=['not_declared_complete','original_not_supplied','exact_uninterpreted_inventory','standard_inventory_mismatch','standard_inventory_matches'];
const SOURCE_STATUS=['no_source_pin','original_not_supplied','exact_bytes_match'];
const AUTHORITY=['actual_time_worked_verified','billing_truth_verified','source_authenticity_verified',
  'actual_inventory_completeness_verified','allocation_correctness_verified','causal_effect_verified',
  'realized_savings_verified','deployment_authorized','execution_authorized','external_sharing_authorized'];
const {requireValue:need,exact,pin,ident,canonical,digest,seal,verify,equal,index}=s;
const clone=x=>JSON.parse(canonical(x));
const compare=(a,b)=>a<b?-1:a>b?1:0;
const sorted=(rows,key)=>rows.slice().sort((a,b)=>compare(key(a),key(b)));
const encoder=new TextEncoder(),decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
const flags=keys=>Object.fromEntries(keys.map(k=>[k,false]));
const sum=(rows,fn)=>rows.reduce((n,r)=>n+fn(r),0);

function scopeKey(scope){
  return scope.kind+'|'+(scope.unit_id||'')+'|'+scope.arm;
}
function normalizeScope(scope,plan){
  exact(scope,['kind','unit_id','arm'],'measurement inventory scope');
  need(KINDS.includes(scope.kind)&&s.ARMS.includes(scope.arm),'Unknown measurement inventory scope.');
  if(scope.kind==='shared_nonlabor')need(scope.unit_id===null,'Shared inventory has no unit allocation.');
  else s.studyUnit(plan,scope.unit_id);
  return {...scope};
}
function windowFor(scope,protocol){
  if(scope.kind==='shared_nonlabor')return null;
  const w=protocol.windows.find(r=>r.unit_id===scope.unit_id&&r.arm===scope.arm);
  need(w,'Measurement inventory window unavailable.');
  return {start_minute:w.start_minute,end_minute:w.end_minute};
}
function scopeCoverage(scope,ledger){
  if(scope.kind==='shared_nonlabor')return ledger.shared_coverage[scope.arm];
  return ledger.coverage.find(r=>r.unit_id===scope.unit_id&&r.arm===scope.arm)||null;
}
function coverageValues(scope,ledger){
  const [flag,key]=COVERAGE[scope.kind],cov=scopeCoverage(scope,ledger);
  const closed=scope.kind==='shared_nonlabor'?null:cov?.window_closed_declared===true;
  return {complete_declared:cov?.[flag]===true,inventory_file_pin:cov?.[key]??null,window_closed_declared:closed};
}
function plannedScopes(plan){
  return [
    ...plan.units.flatMap(u=>s.ARMS.flatMap(arm=>CELL_KINDS.map(kind=>({kind,unit_id:u.unit_id,arm})))),
    ...s.ARMS.map(arm=>({kind:'shared_nonlabor',unit_id:null,arm}))
  ];
}
function rowsFor(scope,ledger){
  const matches=r=>r.unit_id===scope.unit_id&&r.arm===scope.arm;
  if(scope.kind==='attempt')return sorted(ledger.delivery.filter(matches),r=>r.truth_id);
  if(scope.kind==='labor')return sorted(ledger.labor.filter(matches),r=>r.interval_id);
  if(scope.kind==='nonlabor')return sorted(ledger.nonlabor.filter(matches),r=>r.receipt_id);
  return sorted(ledger.shared_nonlabor.filter(r=>r.arm===scope.arm),r=>r.receipt_id);
}
function rowId(kind,row){
  return kind==='attempt'?row.truth_id:kind==='labor'?row.interval_id:row.receipt_id;
}
async function inventoryRows(scope,ledger,plan){
  const rows=rowsFor(scope,ledger);
  if(scope.kind==='attempt'){
    const unit=s.studyUnit(plan,scope.unit_id),by=index(rows,r=>r.truth_id,'delivery opportunity');
    const result=[];
    // Include every planned opportunity, even one missing from the ledger.
    // The exported inventory cannot silently manufacture missing ledger rows.
    for(const truth of sorted(unit.truth,t=>t.truth_id)){
      const row=by.get(truth.truth_id);
      result.push({row_id:truth.truth_id,row_sha256:row?await digest(row):null,
        row_present:!!row,disposition:row?.status||'not_recorded',
        attempts:row?await Promise.all((row.attempts||[]).map(async a=>({
          attempt_id:a.attempt_id,attempt_sha256:await digest(a),status:a.status
        }))):[]});
    }
    return result;
  }
  const result=[];
  for(const row of rows){
    const base={row_id:rowId(scope.kind,row),row_sha256:await digest(row),row_present:true};
    if(scope.kind==='labor')result.push({...base,source_file_sha256:row.evidence_sha256,
      phase:row.phase,minutes:row.end_minute-row.start_minute});
    else result.push({...base,source_file_sha256:row.source_sha256,category:row.category,
      currency:row.currency,minor_units:row.minor_units,basis:row.basis});
  }
  return result;
}
function totals(kind,rows){
  if(kind==='attempt')return {
    planned_opportunity_count:rows.length,retained_opportunity_row_count:rows.filter(r=>r.row_present).length,
    attempt_count:sum(rows,r=>r.attempts.length),
    reviewed_attempt_count:sum(rows,r=>r.attempts.filter(a=>a.status==='reviewed').length),
    unfinished_or_pending_attempt_count:sum(rows,r=>r.attempts.filter(a=>['started','review_pending'].includes(a.status)).length),
    failed_or_timeout_attempt_count:sum(rows,r=>r.attempts.filter(a=>['failed','timeout'].includes(a.status)).length)
  };
  if(kind==='labor')return {interval_count:rows.length,declared_minutes:sum(rows,r=>r.minutes),
    phase_minutes:Object.fromEntries(s.PHASES.map(p=>[p,sum(rows.filter(r=>r.phase===p),r=>r.minutes)]))};
  return {receipt_count:rows.length,declared_minor_units:sum(rows,r=>r.minor_units),
    amount_by_basis:Object.fromEntries(BASES.map(b=>[b,sum(rows.filter(r=>r.basis===b),r=>r.minor_units)])),
    receipt_count_by_basis:Object.fromEntries(BASES.map(b=>[b,rows.filter(r=>r.basis===b).length]))};
}
async function buildInventory({plan,planPin,protocol,protocolPin,ledger,scope}){
  const normalized=normalizeScope(scope,plan);
  const rows=await inventoryRows(normalized,ledger,plan),summary=totals(normalized.kind,rows);
  const document=await seal(INVENTORY,{
    plan_sha256:planPin,protocol_sha256:protocolPin,scope:normalized,
    observation_window:windowFor(normalized,protocol),currency:plan.currency,
    labor_policy_sha256:protocol.labor_policy_sha256,cost_policy_sha256:protocol.cost_policy_sha256,
    rows,summary,exact_declared_inventory:true,
    actual_inventory_completeness_verified:false,source_authenticity_verified:false,billing_truth_verified:false,
    actual_time_worked_verified:false,execution_authorized:false,external_sharing_authorized:false
  },'inventory_sha256');
  need(encoder.encode(canonical(document)+'\n').byteLength<=MAX_FILE_BYTES,'Measurement inventory exceeds local file budget.');
  return document;
}
async function hashBytes(raw){
  const hash=await crypto.subtle.digest('SHA-256',raw);
  return Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
}
export async function inventoryFilePin(doc){
  return hashBytes(encoder.encode(canonical(doc)+'\n'));
}
function withoutCoverageAssertions(spec){
  // Validate all exact retained measurement rows through the original ledger
  // validator before generating a new inventory. Existing completeness pins
  // are not prerequisites for creating those pins. Do not mutate the draft.
  const next=clone(spec);
  exact(next,SPEC_FIELDS,'delivery ledger draft');
  for(const c of next.coverage){
    for(const kind of CELL_KINDS){
      const [flag,key]=COVERAGE[kind];c[flag]=false;c[key]=null;
    }
  }
  for(const arm of s.ARMS)next.shared_coverage[arm]={complete_declared:false,inventory_sha256:null};
  return next;
}
export async function prepareDraftInventory({basis,reviewPin,protocol,protocolPin,draft,scope,confirmed}){
  need(confirmed===true,'Explicit exact retained inventory preparation required.');
  const normalized=normalizeScope(scope,basis.plan);
  const coverage=coverageValues(normalized,draft);
  need(normalized.kind==='shared_nonlabor'||coverage.window_closed_declared===true,'Declare the selected observation window closed before preparing a complete inventory.');
  const ledger=await e.freezeLedger(basis,reviewPin,protocol,protocolPin,withoutCoverageAssertions(draft),true);
  const document=await buildInventory({plan:basis.plan,planPin:basis.planPin,protocol,protocolPin,ledger,scope:normalized});
  return {document,file_sha256:await inventoryFilePin(document),scope:normalized,
    inventory_sha256:document.inventory_sha256,actual_inventory_completeness_verified:false,execution_authorized:false};
}
export function attachInventoryPin(draft,scope,plan,filePin,confirmed){
  need(confirmed===true,'Explicit declaration of the exact selected inventory required.');
  pin(filePin,'exact inventory file byte pin');
  const normalized=normalizeScope(scope,plan),next=clone(draft),cov=scopeCoverage(normalized,next);
  need(cov,'Selected coverage row unavailable.');
  need(normalized.kind==='shared_nonlabor'||cov.window_closed_declared===true,'Selected observation window is not declared closed.');
  const [flag,key]=COVERAGE[normalized.kind];
  cov[flag]=true;cov[key]=filePin;
  return next;
}
export async function verifyDraftInventory(prepared,{basis,reviewPin,protocol,protocolPin,draft,scope}){
  exact(prepared,['document','file_sha256','scope','inventory_sha256','actual_inventory_completeness_verified','execution_authorized'],'prepared measurement inventory');
  const expected=await prepareDraftInventory({basis,reviewPin,protocol,protocolPin,draft,scope,confirmed:true});
  need(equal(expected,prepared),'Selected measurement rows changed; prepare the inventory again.');
  return prepared;
}
async function readFiles(files,expected,kind,{parse=false}={}){
  need(Array.isArray(files)&&files.length<=MAX_FILES,'Selected measurement file count exceeds budget.');
  let total=0;
  for(const f of files){
    need(f&&Number.isSafeInteger(f.size)&&f.size>0&&f.size<=MAX_FILE_BYTES&&typeof f.arrayBuffer==='function','Choose a bounded local original measurement file.');
    total+=f.size;
    need(total<=MAX_TOTAL_BYTES,'Selected measurement artifacts exceed aggregate budget.');
  }
  const found=new Map();
  for(const f of files){
    const raw=await f.arrayBuffer();
    need(raw.byteLength===f.size,'Selected original measurement file changed during read.');
    const sha256=await hashBytes(raw);
    need(expected.has(sha256),'Supplied '+kind+' file does not match an independently frozen original pin.');
    need(!found.has(sha256),'Duplicate supplied '+kind+' file.');
    let value=null;
    if(parse){
      try{value=parseStrictJson(decoder.decode(raw));}
      catch(_){/* Non-standard original inventory remains an exact opaque artifact. */}
    }
    found.set(sha256,{sha256,bytes:raw.byteLength,value});
  }
  return found;
}
function sourceRows(ledger){
  return [
    ...ledger.labor.map(row=>({kind:'labor',scope:{kind:'labor',unit_id:row.unit_id,arm:row.arm},
      id:row.interval_id,pin:row.evidence_sha256,minutes:row.end_minute-row.start_minute,minor_units:null,basis:null})),
    ...ledger.nonlabor.map(row=>({kind:'nonlabor',scope:{kind:'nonlabor',unit_id:row.unit_id,arm:row.arm},
      id:row.receipt_id,pin:row.source_sha256,minutes:null,minor_units:row.minor_units,basis:row.basis})),
    ...ledger.shared_nonlabor.map(row=>({kind:'shared_nonlabor',scope:{kind:'shared_nonlabor',unit_id:null,arm:row.arm},
      id:row.receipt_id,pin:row.source_sha256,minutes:null,minor_units:row.minor_units,basis:row.basis}))
  ];
}
function repeatedSources(rows){
  const groups=new Map();
  for(const row of rows){
    if(row.source_file_sha256===null)continue;
    if(!groups.has(row.source_file_sha256))groups.set(row.source_file_sha256,[]);
    groups.get(row.source_file_sha256).push({kind:row.kind,row_id:row.row_id,scope:row.scope});
  }
  return sorted([...groups.entries()].filter(([,r])=>r.length>1).map(([source_file_sha256,rows])=>({
    source_file_sha256,rows:sorted(rows,r=>scopeKey(r.scope)+'|'+r.row_id)
  })),r=>r.source_file_sha256);
}
async function inspectScope(scope,ctx,found){
  const cov=coverageValues(scope,ctx.ledger),expected=await buildInventory({...ctx,scope});
  const original=cov.inventory_file_pin?found.get(cov.inventory_file_pin)||null:null;
  let status='not_declared_complete';
  if(cov.complete_declared){
    if(!original)status='original_not_supplied';
    else if(original.value?.format!==INVENTORY)status='exact_uninterpreted_inventory';
    else{
      try{
        await verify(original.value,original.value.inventory_sha256,INVENTORY,'inventory_sha256');
        status=equal(original.value,expected)?'standard_inventory_matches':'standard_inventory_mismatch';
      }catch(_){status='standard_inventory_mismatch';}
    }
  }
  return {
    scope,window_closed_declared:cov.window_closed_declared,complete_declared:cov.complete_declared,
    frozen_inventory_file_sha256:cov.inventory_file_pin,
    original_file_bytes_matched:original!==null,original_file_bytes:original?.bytes??null,
    inspection_status:status,expected_standard_inventory_sha256:expected.inventory_sha256,
    exact_declared_row_summary:expected.summary
  };
}
function aggregateScopes(rows){
  return {scope_count:rows.length,declared_complete_scope_count:rows.filter(r=>r.complete_declared).length,
    status_counts:Object.fromEntries(STATUS.map(k=>[k,rows.filter(r=>r.inspection_status===k).length])),
    exact_standard_inventory_scope_count:rows.filter(r=>r.inspection_status==='standard_inventory_matches').length};
}
function aggregateSources(rows){
  const labor=rows.filter(r=>r.kind==='labor'),cost=rows.filter(r=>r.kind!=='labor');
  const matched=r=>r.status==='exact_bytes_match';
  function costGroup(list){
    return {receipt_count:list.length,declared_minor_units:sum(list,r=>r.minor_units),
      original_matched_minor_units:sum(list.filter(matched),r=>r.minor_units),
      by_basis:Object.fromEntries(BASES.map(b=>{
        const selected=list.filter(r=>r.basis===b);
        return [b,{receipt_count:selected.length,declared_minor_units:sum(selected,r=>r.minor_units),
          original_matched_minor_units:sum(selected.filter(matched),r=>r.minor_units)}];
      }))};
  }
  return {source_row_count:rows.length,source_status_counts:Object.fromEntries(SOURCE_STATUS.map(k=>[k,rows.filter(r=>r.status===k).length])),
    labor:{interval_count:labor.length,declared_minutes:sum(labor,r=>r.minutes),
      original_matched_minutes:sum(labor.filter(matched),r=>r.minutes)},
    variable_nonlabor:costGroup(cost.filter(r=>r.kind==='nonlabor')),
    shared_nonlabor:costGroup(cost.filter(r=>r.kind==='shared_nonlabor')),
    combined_nonlabor:costGroup(cost)};
}
export async function inspectMeasurement({studyCheckpoint,studyCheckpointPin,inventoryFiles,sourceFiles,confirmed}){
  need(confirmed===true,'Explicit independent retained measurement inspection required.');
  const restored=await session.restore(studyCheckpoint,studyCheckpointPin,true),{state,derived}=restored;
  need(derived.stage==='report'&&derived.delivery_report&&state.ledger,'Freeze the original delivery ledger before measurement inspection.');
  const ctx={plan:state.plan,planPin:state.plan_pin,protocol:state.protocol,protocolPin:state.protocol_pin,ledger:state.ledger};
  const scopes=plannedScopes(state.plan),sourceEntries=sourceRows(state.ledger);
  const expectedInventory=new Set(scopes.map(sc=>coverageValues(sc,state.ledger).inventory_file_pin).filter(Boolean));
  const expectedSource=new Set(sourceEntries.map(r=>r.pin).filter(Boolean));
  need(Array.isArray(inventoryFiles)&&Array.isArray(sourceFiles)&&inventoryFiles.length+sourceFiles.length<=MAX_FILES,
    'Total original measurement artifact count exceeds budget.');
  const totalBytes=[...inventoryFiles,...sourceFiles].reduce((n,f)=>n+(Number.isSafeInteger(f?.size)?f.size:MAX_TOTAL_BYTES+1),0);
  need(totalBytes<=MAX_TOTAL_BYTES,'Total original measurement bytes exceed budget.');
  const inv=await readFiles(inventoryFiles,expectedInventory,'inventory',{parse:true});
  const src=await readFiles(sourceFiles,expectedSource,'source');
  const scopeRows=[];
  for(const scope of scopes)scopeRows.push(await inspectScope(scope,ctx,inv));
  const sourceResults=sorted(sourceEntries.map(r=>{
    const f=r.pin===null?null:src.get(r.pin)||null;
    return {kind:r.kind,scope:r.scope,row_id:r.id,source_file_sha256:r.pin,
      status:r.pin===null?'no_source_pin':f?'exact_bytes_match':'original_not_supplied',
      original_file_bytes:f?.bytes??null,minutes:r.minutes,minor_units:r.minor_units,basis:r.basis};
  }),r=>scopeKey(r.scope)+'|'+r.row_id);
  const repeated=repeatedSources(sourceResults);
  const total={inventory:aggregateScopes(scopeRows),sources:aggregateSources(sourceResults)};
  const arms=Object.fromEntries(s.ARMS.map(arm=>[arm,{
    inventory:aggregateScopes(scopeRows.filter(r=>r.scope.arm===arm)),
    sources:aggregateSources(sourceResults.filter(r=>r.scope.arm===arm))
  }]));
  const result=await seal(REPORT,{
    study_checkpoint_sha256:studyCheckpointPin,plan_sha256:state.plan_pin,protocol_sha256:state.protocol_pin,
    ledger_sha256:state.ledger_pin,delivery_report_sha256:derived.delivery_report.report_sha256,
    currency:state.plan.currency,existing_declared_delivery_decision:derived.delivery_report.decision,
    supplied_inventory_file_count:inv.size,supplied_source_file_count:src.size,
    expected_distinct_inventory_file_count:expectedInventory.size,expected_distinct_source_file_count:expectedSource.size,
    scopes:scopeRows,source_rows:sourceResults,repeated_source_artifacts:repeated,total,arms,
    original_delivery_report_modified:false,automatic_grade_performed:false,
    contains_private_scope_identifiers:true,...flags(AUTHORITY)
  },'inspection_sha256');
  need(encoder.encode(canonical(result)).byteLength<=MAX_REPORT_BYTES,'Measurement inspection exceeds local report budget.');
  return result;
}
export async function verifyMeasurement(result,expected,inputs){
  await verify(result,expected,REPORT,'inspection_sha256');
  const rebuilt=await inspectMeasurement({...inputs,confirmed:true});
  need(equal(rebuilt,result),'Measurement inspection does not recompute from the exact selected original artifacts.');
  return result;
}
