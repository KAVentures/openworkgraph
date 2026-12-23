/* Join reviewed native target assignments to the EXISTING local automation
 * run evidence store. Explicit mapping, complete pinned paging and separate
 * reported-spec/outcome indicators. No new runtime or telemetry store.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as P from './implementation_delivery_skill_portfolio.js';
import * as F from './implementation_delivery_skill_target_fleet.js';

export const MAP='openworkgraph.native-target-runtime-mapping.v1';
export const SNAPSHOT='openworkgraph.native-target-runtime-evidence.v1';
export const REPORT='openworkgraph.native-target-runtime-coverage.v1';
export const RUN_STATES=Object.freeze(['succeeded','failed','handed_to_human','cancelled','running']);
export const ATTRIBUTION=Object.freeze(['declared_expected_spec','declared_other_spec','unknown_spec']);
export const UNMAPPED=Object.freeze(['no_retained_monitoring_deployment','mapping_not_yet_reviewed','shared_runtime_cannot_disaggregate',
  'monitoring_access_unavailable','separate_monitoring_scope_required']);
export const COVERAGE=Object.freeze(['not_mapped','mapped_not_collected','collected_empty','collected_reported_runs']);
export const PAGE_SIZE=100,MAX_RUNS=2000,MAX_TOTAL_RUNS=10000,MAX_MAPPED=50;
const MAX_BYTES=8*1024*1024-1,enc=new TextEncoder();
const FLAGS=['execution_authorized','deployment_verified','production_approval_granted','actual_runtime_identity_verified',
  'actual_executed_skill_verified','actual_reported_spec_verified','business_outcome_verified','source_authenticity_verified',
  'complete_runtime_population_verified','causal_effect_verified','external_sharing_authorized','actual_chronology_verified',
  'provider_contacted','runtime_contacted','new_runtime_store_created'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const sort=(rows,fn)=>rows.slice().sort((a,b)=>fn(a)<fn(b)?-1:fn(a)>fn(b)?1:0);
const copy=x=>JSON.parse(canonical(x));
const time=(x,min=0)=>integer(x,min,P.MAX_MINUTE,'declared UTC minute');
const utc=m=>new Date(time(m)*60000).toISOString();
function budget(x){need(enc.encode(canonical(x)).byteLength<=MAX_BYTES,'Runtime evidence exceeds local document budget.');}
function nullablePin(v){if(v!==null)pin(v);}
function dep(v){need(typeof v==='string'&&/^dep_[a-f0-9]{16}$/.test(v),'Invalid retained deployment reference.');return v;}
function runId(v){need(typeof v==='string'&&/^[\x20-\x7e]{1,128}$/.test(v),'Invalid retained run reference.');return v;}
function zero(keys){return Object.fromEntries(keys.map(k=>[k,0]));}
function validateCounts(v,keys,n){
  exact(v,keys,'reported count partition');for(const k of keys)integer(v[k],0,n,'reported partition count');
  need(Object.values(v).reduce((a,b)=>a+b,0)===n,'Reported partition does not match retained denominator.');
}
function checkFlags(v){need(FLAGS.every(k=>v[k]===false),'Runtime evidence asserts unsupported authority.');}
/* The local run store emits naive UTC ISO datetimes with Z and optional
 * microseconds. Preserve exact ordering even below JS millisecond precision. */
export function timestampKey(s){
  need(typeof s==='string','Invalid retained UTC timestamp.');
  const m=/^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,6}))?Z$/.exec(s);
  need(m,'Invalid retained UTC timestamp.');
  const key=m[1]+'.'+(m[2]??'').padEnd(6,'0')+'Z';
  const ms=Date.parse(key);
  need(Number.isFinite(ms)&&new Date(ms).toISOString().slice(0,23)===key.slice(0,23),'Invalid retained UTC calendar timestamp.');
  return key;
}
function timestampOrder(a,b){
  const aa=timestampKey(a.started_at),bb=timestampKey(b.started_at);
  return aa>bb?-1:aa<bb?1:a.reference.run_id<b.reference.run_id?-1:a.reference.run_id>b.reference.run_id?1:0;
}
function validateMappingSpec(s){
  exact(s,['reviewer_id','review_record_sha256','declared_review_minute','window_from_minute','window_before_minute','selections'],
    'reviewed target runtime mapping declaration');
  ident(s.reviewer_id,'opaque mapping reviewer');pin(s.review_record_sha256);
  time(s.window_from_minute);time(s.window_before_minute,s.window_from_minute+1);time(s.declared_review_minute,s.window_before_minute);
  need(s.window_before_minute-s.window_from_minute<=366*1440,'Runtime evidence window exceeds one year.');
  need(Array.isArray(s.selections)&&s.selections.length<=F.MAX_TARGETS,'Invalid bounded runtime mapping population.');
  index(s.selections,x=>x.request_sha256,'target runtime mapping');
}
function mappingProjection(fleet,s){
  validateMappingSpec(s);
  need(s.declared_review_minute>=fleet.declared_frozen_minute,'Mapping review precedes frozen target inventory.');
  const by=index(s.selections,x=>x.request_sha256,'selected runtime mapping'),deployments=new Set();
  need(by.size===fleet.requests.length,'Every selected target requires an explicit mapping or unmapped declaration.');
  const rows=fleet.requests.map(e=>{
    const r=e.request,m=by.get(e.request_sha256);
    exact(m,['request_sha256','deployment_id','expected_reported_spec_sha256','mapping_review_sha256','unmapped_reason'],'selected target runtime mapping');
    pin(m.request_sha256);pin(m.mapping_review_sha256);
    if(m.deployment_id===null){
      need(m.expected_reported_spec_sha256===null&&UNMAPPED.includes(m.unmapped_reason),'Unmapped target requires an explicit reviewed reason.');
    }else{
      dep(m.deployment_id);pin(m.expected_reported_spec_sha256,'reviewed expected reported spec');need(m.unmapped_reason===null,'Mapped target cannot have an unmapped reason.');
      need(!deployments.has(m.deployment_id),'A retained deployment cannot be assigned to multiple selected targets; disaggregate or leave unmapped.');
      deployments.add(m.deployment_id);
      need(s.window_from_minute>=r.declared_issued_minute,'Mapped run window begins before original target request.');
    }
    return {project_id:r.project_id,skill_name:r.skill_name,target_id:r.target_id,target_binding_sha256:r.target_binding_sha256,
      assignment_sha256:r.assignment_sha256,decision_sha256:r.decision_sha256,desired_package_sha256:r.desired_package_sha256,
      desired_skill_sha256:r.desired_skill_sha256,original_request_issued_minute:r.declared_issued_minute,
      original_declared_release_valid_until_minute:r.declared_release_valid_until_minute,...copy(m)};
  });
  need(deployments.size<=MAX_MAPPED,'Too many distinct selected monitoring deployments.');
  return sort(rows,r=>r.request_sha256);
}
async function mapDoc(fleet,fleetPin,s){
  const rows=mappingProjection(fleet,s);
  const mapped=rows.filter(r=>r.deployment_id!==null).length;
  const result=await seal(MAP,{scope_sha256:fleet.scope_sha256,fleet_scope_sha256:fleetPin,reviewer_id:s.reviewer_id,
    review_record_sha256:s.review_record_sha256,declared_review_minute:s.declared_review_minute,window_from_minute:s.window_from_minute,
    window_before_minute:s.window_before_minute,selected_target_assignment_count:rows.length,mapped_target_assignment_count:mapped,
    unmapped_target_assignment_count:rows.length-mapped,rows,window_basis:'reported_run_start_half_open_utc',
    expected_spec_is_reviewed_mapping_declaration:true,original_file_contents_included:false,raw_run_contents_included:false,
    declared_time_only:true,...flags()},'mapping_sha256');
  budget(result);return result;
}
export async function makeRuntimeMapping(b,fleet,fleetPin,spec,confirmed){
  need(confirmed===true,'Explicit complete reviewed target/runtime mapping required.');
  await F.verifyTargetFleetScope(b,fleet,fleetPin);
  time(spec.declared_review_minute,fleet.declared_frozen_minute);
  need(spec.declared_review_minute<=b.release.declared_review_minute,'Mapping review is after current declared company review.');
  return mapDoc(fleet,fleetPin,spec);
}
function specFromMap(v){
  return {reviewer_id:v.reviewer_id,review_record_sha256:v.review_record_sha256,declared_review_minute:v.declared_review_minute,
    window_from_minute:v.window_from_minute,window_before_minute:v.window_before_minute,selections:v.rows.map(r=>
      Object.fromEntries(['request_sha256','deployment_id','expected_reported_spec_sha256','mapping_review_sha256','unmapped_reason'].map(k=>[k,r[k]])))};
}
export async function verifyRuntimeMapping(b,fleet,fleetPin,v,expected){
  budget(v);await verify(v,expected,MAP,'mapping_sha256');checkFlags(v);
  need(equal(v,await makeRuntimeMapping(b,fleet,fleetPin,specFromMap(v),true)),'Exact runtime mapping differs from original selected target population.');
  return v;
}
/* Standalone local collection checks the pinned mapping's full schema.
 * Final reconciliation additionally reconstructs its original fleet scope. */
export async function inspectRuntimeMapping(v,expected){
  budget(v);await verify(v,expected,MAP,'mapping_sha256');checkFlags(v);
  exact(v,['format','scope_sha256','fleet_scope_sha256','reviewer_id','review_record_sha256','declared_review_minute','window_from_minute',
    'window_before_minute','selected_target_assignment_count','mapped_target_assignment_count','unmapped_target_assignment_count','rows',
    'window_basis','expected_spec_is_reviewed_mapping_declaration','original_file_contents_included','raw_run_contents_included',
    'declared_time_only',...FLAGS,'mapping_sha256'],'reviewed runtime mapping');
  pin(v.scope_sha256);pin(v.fleet_scope_sha256);validateMappingSpec(specFromMap(v));
  need(v.window_basis==='reported_run_start_half_open_utc'&&v.expected_spec_is_reviewed_mapping_declaration===true&&
    v.original_file_contents_included===false&&v.raw_run_contents_included===false&&v.declared_time_only===true,'Unexpected runtime mapping assertions.');
  const seen=new Set(),deployments=new Set();
  for(const r of v.rows){
    exact(r,['project_id','skill_name','target_id','target_binding_sha256','assignment_sha256','decision_sha256','desired_package_sha256',
      'desired_skill_sha256','original_request_issued_minute','original_declared_release_valid_until_minute','request_sha256','deployment_id',
      'expected_reported_spec_sha256','mapping_review_sha256','unmapped_reason'],'selected runtime mapping row');
    for(const k of ['project_id','skill_name','target_id'])ident(r[k],k);
    for(const k of ['target_binding_sha256','assignment_sha256','decision_sha256','desired_package_sha256','desired_skill_sha256',
      'request_sha256','mapping_review_sha256'])pin(r[k],k);
    time(r.original_request_issued_minute);time(r.original_declared_release_valid_until_minute,r.original_request_issued_minute+1);
    need(!seen.has(r.request_sha256),'Duplicate selected target runtime mapping.');seen.add(r.request_sha256);
    if(r.deployment_id===null)need(r.expected_reported_spec_sha256===null&&UNMAPPED.includes(r.unmapped_reason),'Invalid unmapped declaration.');
    else{
      dep(r.deployment_id);pin(r.expected_reported_spec_sha256);
      need(r.unmapped_reason===null&&v.window_from_minute>=r.original_request_issued_minute&&!deployments.has(r.deployment_id),
        'Duplicate deployment, invalid mapped window or conflicting unmapped declaration.');
      deployments.add(r.deployment_id);
    }
  }
  need(equal(v.rows,sort(v.rows,r=>r.request_sha256))&&v.rows.length===v.selected_target_assignment_count&&deployments.size<=MAX_MAPPED&&
    v.mapped_target_assignment_count===deployments.size&&v.unmapped_target_assignment_count===v.rows.length-deployments.size,'Mapping count or order differs.');
  return v;
}
function mappingRow(m,requestPin){
  pin(requestPin);const row=m.rows.find(r=>r.request_sha256===requestPin);
  need(row&&row.deployment_id!==null,'Select an explicitly mapped target assignment.');return row;
}
export function runtimeFilters(m){
  return {status:null,run_id:null,step_id:null,step_status:null,started_from:utc(m.window_from_minute),
    started_before:utc(m.window_before_minute),attribution:'any'};
}
function validateRun(row,m,r){
  exact(row,['reference','attribution','run_id','started_at','finished_at','status','reported_spec_sha256',
    'outcome_reported_verified','step_count'],'retained minimized run evidence');
  exact(row.reference,['deployment_id','run_id','run_sha256'],'exact retained run reference');
  need(row.reference.deployment_id===r.deployment_id&&row.reference.run_id===row.run_id,'Run reference differs from selected mapped deployment.');
  runId(row.run_id);pin(row.reference.run_sha256);nullablePin(row.reported_spec_sha256);
  const start=timestampKey(row.started_at);
  need(start>=timestampKey(utc(m.window_from_minute))&&start<timestampKey(utc(m.window_before_minute)),'Retained run is outside selected half-open window.');
  if(row.finished_at!==null)need(timestampKey(row.finished_at)>=start,'Reported run finish precedes start.');
  need(RUN_STATES.includes(row.status),'Unknown reported run status.');
  need(row.status!=='running'||row.finished_at===null,'Running report cannot have a finished timestamp.');
  need(row.outcome_reported_verified===null||typeof row.outcome_reported_verified==='boolean','Invalid reported outcome flag.');
  need(['unknown','no_attached_design','attached_design','declared_other'].includes(row.attribution),'Invalid run attribution declaration.');
  integer(row.step_count,0,100,'reported retained run step count');return row;
}
function validateAttribution(row,attached){
  const expected=row.reported_spec_sha256===null?'unknown':attached===null?'no_attached_design':
    attached===row.reported_spec_sha256?'attached_design':'declared_other';
  need(row.attribution===expected,'Run attribution differs from retained attached design and reported spec.');
}
function pageProjection(page,m,r,offset,population){
  need(page&&page.format==='openworkgraph.retained-run-evidence.v1'&&page.deployment_id===r.deployment_id,
    'Wrong retained run evidence endpoint or selected deployment.');
  need(page.reported_by_the_automation_not_verified_by_owg===true&&page.execution_authorized===false&&page.causal_claims===false&&
    page.business_outcomes_verified===false&&page.source_state_verified===false&&page.runtime_contacted===false,'Unexpected run evidence authority flags.');
  need(equal(page.filters,runtimeFilters(m)),'Retained run evidence filters differ from complete selected window.');
  pin(page.population_sha256);if(population!==null)need(page.population_sha256===population,'Retained run population changed during pagination.');
  nullablePin(page.attached_design_sha256);
  integer(page.matching_runs,0,MAX_RUNS,'selected retained run population');
  integer(page.matching_steps,0,MAX_RUNS*100,'selected retained step population');
  validateCounts(page.status_counts,RUN_STATES,page.matching_runs);
  need(page.offset===offset&&Array.isArray(page.rows)&&page.rows.length===Math.min(PAGE_SIZE,page.matching_runs-offset),
    'Retained run evidence page is incomplete or out of sequence.');
  const next=offset+page.rows.length<page.matching_runs?offset+page.rows.length:null;
  need(page.next_offset===next,'Retained run evidence next offset differs.');
  const rows=page.rows.map(row=>{
    const out=Object.fromEntries(['reference','attribution','run_id','started_at','finished_at','status','reported_spec_sha256',
      'outcome_reported_verified','step_count'].map(k=>[k,row[k]]));
    validateRun(out,m,r);validateAttribution(out,page.attached_design_sha256);return out;
  });
  return {population_sha256:page.population_sha256,attached_design_sha256:page.attached_design_sha256,
    matching_runs:page.matching_runs,matching_steps:page.matching_steps,status_counts:page.status_counts,rows,next_offset:next};
}
function runSummary(rows,r){
  const bySpec=zero(ATTRIBUTION),status=zero(RUN_STATES),outcomes={reported_true:0,reported_false:0,not_reported:0};
  const specStatus=Object.fromEntries(ATTRIBUTION.map(a=>[a,zero(RUN_STATES)]));
  let afterExpiry=0,steps=0;
  for(const row of rows){
    const attr=row.reported_spec_sha256===null?ATTRIBUTION[2]:row.reported_spec_sha256===r.expected_reported_spec_sha256?ATTRIBUTION[0]:ATTRIBUTION[1];
    bySpec[attr]++;status[row.status]++;specStatus[attr][row.status]++;steps+=row.step_count;
    outcomes[row.outcome_reported_verified===null?'not_reported':row.outcome_reported_verified?'reported_true':'reported_false']++;
    if(timestampKey(row.started_at)>=timestampKey(utc(r.original_declared_release_valid_until_minute)))afterExpiry++;
  }
  return {reported_spec_counts:bySpec,status_counts:status,status_counts_by_reported_spec:specStatus,
    outcome_flag_counts:outcomes,retained_step_count:steps,runs_starting_at_or_after_original_declared_expiry:afterExpiry};
}
async function snapshotDoc(m,mPin,r,meta,rows){
  integer(meta.matching_runs,0,MAX_RUNS,'complete retained run count');integer(meta.matching_steps,0,MAX_RUNS*100,'complete retained step count');
  pin(meta.population_sha256);nullablePin(meta.attached_design_sha256);
  need(Array.isArray(rows)&&rows.length===meta.matching_runs,'Retained run population is incomplete.');
  const seen=new Set(),hashes=new Set();let prior=null;
  for(const row of rows){
    validateRun(row,m,r);validateAttribution(row,meta.attached_design_sha256);
    need(!seen.has(row.run_id)&&!hashes.has(row.reference.run_sha256),'Duplicate retained run reference or digest.');
    if(prior)need(timestampOrder(prior,row)<0,'Retained run page order differs.');
    seen.add(row.run_id);hashes.add(row.reference.run_sha256);prior=row;
  }
  const summary=runSummary(rows,r);
  need(summary.retained_step_count===meta.matching_steps&&equal(summary.status_counts,meta.status_counts),'Retained run rows do not reconcile to source page totals.');
  const result=await seal(SNAPSHOT,{mapping_sha256:mPin,scope_sha256:m.scope_sha256,fleet_scope_sha256:m.fleet_scope_sha256,
    request_sha256:r.request_sha256,deployment_id:r.deployment_id,expected_reported_spec_sha256:r.expected_reported_spec_sha256,
    window_from_minute:m.window_from_minute,window_before_minute:m.window_before_minute,population_sha256:meta.population_sha256,
    attached_design_sha256:meta.attached_design_sha256,retained_run_count:rows.length,...summary,rows:copy(rows),
    page_count:Math.max(1,Math.ceil(rows.length/PAGE_SIZE)),retained_source_page_population_reconciled:true,
    includes_sensitive_run_identifiers:true,original_activity_labels_included:false,raw_step_contents_included:false,
    independently_authenticated_source_snapshot:false,...flags()},'snapshot_sha256');
  budget(result);return result;
}
/* Explicit local read, injected callback uses existing authenticated search
 * route. Any stale page, missing row, invalid count or over-budget source
 * refuses the entire snapshot; no partial success is returned. */
export async function collectRuntimeSnapshot(m,mPin,requestPin,readPage,confirmed){
  need(confirmed===true&&typeof readPage==='function','Explicit local retained run evidence collection required.');
  await inspectRuntimeMapping(m,mPin);const r=mappingRow(m,requestPin);
  let offset=0,meta=null;const rows=[];
  for(let i=0;i<Math.max(1,Math.ceil(MAX_RUNS/PAGE_SIZE));i++){
    const page=await readPage(r.deployment_id,{...runtimeFilters(m),expected_population_sha256:meta?.population_sha256??null,offset,limit:PAGE_SIZE});
    const v=pageProjection(page,m,r,offset,meta?.population_sha256??null);
    const current=Object.fromEntries(['population_sha256','attached_design_sha256','matching_runs','matching_steps','status_counts'].map(k=>[k,v[k]]));
    if(meta)need(equal(meta,current),'Retained run source metadata changed between pages.');else meta=current;
    rows.push(...v.rows);budget(rows);
    if(v.next_offset===null)return snapshotDoc(m,mPin,r,meta,rows);
    offset=v.next_offset;
  }
  throw Error('Retained run evidence exceeds bounded complete paging.');
}
export async function inspectRuntimeSnapshot(m,mPin,v,expected){
  await inspectRuntimeMapping(m,mPin);budget(v);await verify(v,expected,SNAPSHOT,'snapshot_sha256');checkFlags(v);
  const r=mappingRow(m,v.request_sha256),meta={population_sha256:v.population_sha256,attached_design_sha256:v.attached_design_sha256,
    matching_runs:v.retained_run_count,matching_steps:v.retained_step_count,status_counts:v.status_counts};
  need(equal(v,await snapshotDoc(m,mPin,r,meta,v.rows)),'Exact runtime snapshot differs from retained run population and mapping.');
  return v;
}
export async function makeRuntimeCoverage(b,fleet,fleetPin,history,historyPin,fleetReport,fleetReportPin,m,mPin,snapshots,confirmed){
  need(confirmed===true,'Explicit complete selected target/runtime coverage review required.');
  await F.verifyTargetFleetReport(b,fleet,fleetPin,history,historyPin,fleetReport,fleetReportPin);
  await verifyRuntimeMapping(b,fleet,fleetPin,m,mPin);
  need(Array.isArray(snapshots)&&snapshots.length<=m.mapped_target_assignment_count,'Invalid bounded runtime snapshot population.');
  let total=0;const by=new Map();
  for(const s of snapshots){
    exact(s,['snapshot','snapshot_sha256'],'original independently pinned runtime snapshot');
    await inspectRuntimeSnapshot(m,mPin,s.snapshot,s.snapshot_sha256);
    need(!by.has(s.snapshot.request_sha256),'Duplicate selected runtime snapshot.');
    by.set(s.snapshot.request_sha256,s.snapshot);total+=s.snapshot.retained_run_count;
    need(total<=MAX_TOTAL_RUNS,'Combined retained run population exceeds local review budget.');
  }
  const mapped=index(m.rows,r=>r.request_sha256,'reviewed target/runtime mapping');
  const rows=fleetReport.targets.map(t=>{
    const r=mapped.get(t.request_sha256),s=by.get(t.request_sha256);need(r,'Selected target missing from exact mapping.');
    return {project_id:t.project_id,skill_name:t.skill_name,target_id:t.target_id,request_sha256:t.request_sha256,
      original_decision_sha256:t.decision_sha256,current_release_state:t.current_release_state,target_state:t.target_state,
      original_release_record_current:t.original_release_record_current,latest_selected_files_match:t.latest_selected_files_match,
      latest_capture_sha256:t.latest_capture_sha256,latest_capture_age_minutes:t.latest_capture_age_minutes,
      historical_discrepancy_capture_count:t.historical_discrepancy_capture_count,deployment_id:r.deployment_id,
      expected_reported_spec_sha256:r.expected_reported_spec_sha256,unmapped_reason:r.unmapped_reason,mapping_review_sha256:r.mapping_review_sha256,
      runtime_coverage_state:r.deployment_id===null?COVERAGE[0]:!s?COVERAGE[1]:s.retained_run_count===0?COVERAGE[2]:COVERAGE[3],
      snapshot_sha256:s?.snapshot_sha256??null,population_sha256:s?.population_sha256??null,
      retained_run_count:s?.retained_run_count??null,reported_spec_counts:s?.reported_spec_counts??null,
      status_counts:s?.status_counts??null,status_counts_by_reported_spec:s?.status_counts_by_reported_spec??null,
      outcome_flag_counts:s?.outcome_flag_counts??null,runs_starting_at_or_after_original_declared_expiry:s?.runs_starting_at_or_after_original_declared_expiry??null,
      attached_design_sha256:s?.attached_design_sha256??null,actual_executed_skill_verified:false,business_outcome_verified:false};
  });
  const result=await seal(REPORT,{scope_sha256:fleet.scope_sha256,fleet_scope_sha256:fleetPin,fleet_history_sha256:historyPin,
    fleet_report_sha256:fleetReportPin,mapping_sha256:mPin,current_release_status_sha256:b.releasePin,declared_review_minute:b.release.declared_review_minute,
    window_from_minute:m.window_from_minute,window_before_minute:m.window_before_minute,original_assignment_count:fleet.assignment_count,
    selected_target_assignment_count:rows.length,mapped_target_assignment_count:m.mapped_target_assignment_count,
    collected_target_assignment_count:by.size,known_retained_run_count:total,
    coverage_counts:Object.fromEntries(COVERAGE.map(k=>[k,rows.filter(r=>r.runtime_coverage_state===k).length])),
    rows,uncollected_run_population_unknown:true,unselected_target_population_unknown:true,
    reported_outcomes_are_not_verified_source_outcomes:true,selected_file_match_does_not_establish_executed_skill:true,
    retained_population_pins_not_cross_deployment_atomic:true,includes_original_run_identifiers:false,...flags()},'report_sha256');
  budget(result);return result;
}
export async function verifyRuntimeCoverage(b,fleet,fleetPin,history,historyPin,fleetReport,fleetReportPin,m,mPin,snapshots,v,expected){
  budget(v);await verify(v,expected,REPORT,'report_sha256');
  need(equal(v,await makeRuntimeCoverage(b,fleet,fleetPin,history,historyPin,fleetReport,fleetReportPin,m,mPin,snapshots,true)),
    'Exact runtime coverage report differs from original retained evidence.');return v;
}
