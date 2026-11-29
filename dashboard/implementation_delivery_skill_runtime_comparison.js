/* Deterministic two-window comparison of retained runtime reports.
 * Does not establish executed skill, reporting completeness, outcomes or causality.
 */
import {canonical,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as L from './implementation_delivery_skill_runtime_link.js';
import {MAX_MINUTE} from './implementation_delivery_skill_portfolio.js';

export const FORMAT='openworkgraph.native-target-runtime-window-comparison.v1';
export const STATES=Object.freeze(['both_unmapped','mapping_changed','both_not_collected','earlier_not_collected',
  'later_not_collected','duplicate_run_identity','compared_retained_reports']);
const FLAGS=['execution_authorized','deployment_verified','actual_executed_skill_verified','business_outcome_verified',
  'causal_effect_verified','source_authenticity_verified','independent_reviewer_verified','actual_chronology_verified',
  'complete_runtime_population_verified','statistical_significance_established','external_sharing_authorized',
  'provider_contacted','runtime_contacted','current_release_validity_verified','original_fleet_scope_reconstructed',
  'original_run_identifiers_included','raw_run_contents_included'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const MAX_BYTES=8*1024*1024-1;
const enc=new TextEncoder();
const METRICS=Object.freeze([
  ['all_reported_runs',null],['expected_spec','declared_expected_spec'],
  ['other_spec','declared_other_spec'],['unknown_spec','unknown_spec'],
  ...L.RUN_STATES.map(k=>['status_'+k,k]),
  ['outcome_reported_true','reported_true'],['outcome_reported_false','reported_false'],
  ['outcome_not_reported','not_reported'],['starts_at_or_after_original_declared_expiry',null]
]);
export const METRIC_NAMES=Object.freeze(METRICS.map(x=>x[0]));
const lineageFields=['project_id','skill_name','target_id','target_binding_sha256','assignment_sha256','decision_sha256',
  'desired_package_sha256','desired_skill_sha256','original_request_issued_minute','original_declared_release_valid_until_minute','request_sha256'];
const project=(x,fields)=>Object.fromEntries(fields.map(k=>[k,x[k]]));
function budget(v){need(enc.encode(canonical(v)).byteLength<=MAX_BYTES,'Runtime comparison artifact exceeds local document budget.');}
function ratio(n,d){return d===0?null:{numerator:n,denominator:d};}
function gcd(a,b){a=Math.abs(a);while(b){const x=a%b;a=b;b=x;}return a||1;}
function difference(a,b){
  if(a===null||b===null)return null;
  const n=b.numerator*a.denominator-a.numerator*b.denominator,d=b.denominator*a.denominator;
  need(Number.isSafeInteger(n)&&Number.isSafeInteger(d)&&d>0,'Comparison ratio exceeds exact integer range.');
  const g=gcd(n,d);return {numerator:n/g,denominator:d/g};
}
function window(m,p){return {mapping_sha256:p,from_minute:m.window_from_minute,before_minute:m.window_before_minute,
  duration_minutes:m.window_before_minute-m.window_from_minute,declared_mapping_review_minute:m.declared_review_minute};}
export async function inspectComparisonMappings(early,earlyPin,late,latePin){
  await L.inspectRuntimeMapping(early,earlyPin);await L.inspectRuntimeMapping(late,latePin);
  need(early.scope_sha256===late.scope_sha256&&early.fleet_scope_sha256===late.fleet_scope_sha256,
    'Compare only the same frozen selected target fleet.');
  need(early.window_before_minute<=late.window_from_minute,'Earlier and later windows must be ordered and non-overlapping.');
  need(early.declared_review_minute<=late.declared_review_minute,'Declared mapping review order differs.');
  need(equal(early.rows.map(x=>project(x,lineageFields)),late.rows.map(x=>project(x,lineageFields))),
    'Original target request, exact package, decision or binding lineage differs.');
  return true;
}
async function inspectSnapshotInventory(m,p,items){
  need(Array.isArray(items)&&items.length<=m.mapped_target_assignment_count,'Invalid original runtime snapshot inventory.');
  let count=0;const by=new Map();
  for(const item of items){
    exact(item,['snapshot','snapshot_sha256'],'independently pinned original snapshot');
    await L.inspectRuntimeSnapshot(m,p,item.snapshot,item.snapshot_sha256);
    need(!by.has(item.snapshot.request_sha256),'Duplicate selected runtime snapshot.');
    by.set(item.snapshot.request_sha256,item.snapshot);
    count+=item.snapshot.retained_run_count;need(count<=L.MAX_TOTAL_RUNS,'Retained window exceeds local run budget.');
  }
  return {by,count};
}
function outcomeSummary(s){
  if(!s)return null;
  const n=s.retained_run_count;
  const expected=s.rows.filter(x=>x.reported_spec_sha256===s.expected_reported_spec_sha256);
  const statuses=Object.fromEntries(L.RUN_STATES.map(k=>[k,expected.filter(x=>x.status===k).length]));
  const outcomes={reported_true:0,reported_false:0,not_reported:0};
  for(const x of expected)outcomes[x.outcome_reported_verified===null?'not_reported':x.outcome_reported_verified?'reported_true':'reported_false']++;
  return {snapshot_sha256:s.snapshot_sha256,population_sha256:s.population_sha256,retained_run_count:n,
    expected_spec_run_count:expected.length,attached_design_sha256:s.attached_design_sha256,
    reported_spec_counts:s.reported_spec_counts,status_counts:s.status_counts,outcome_flag_counts:s.outcome_flag_counts,
    expected_spec_status_counts:statuses,expected_spec_outcome_flag_counts:outcomes,
    starts_at_or_after_original_declared_expiry:s.runs_starting_at_or_after_original_declared_expiry,
    retained_step_count:s.retained_step_count};
}
function metricCounts(s){
  const values={all_reported_runs:s.retained_run_count,expected_spec:s.reported_spec_counts.declared_expected_spec,
    other_spec:s.reported_spec_counts.declared_other_spec,unknown_spec:s.reported_spec_counts.unknown_spec,
    outcome_reported_true:s.outcome_flag_counts.reported_true,outcome_reported_false:s.outcome_flag_counts.reported_false,
    outcome_not_reported:s.outcome_flag_counts.not_reported,
    starts_at_or_after_original_declared_expiry:s.starts_at_or_after_original_declared_expiry};
  for(const k of L.RUN_STATES)values['status_'+k]=s.status_counts[k];
  return values;
}
function compareMetrics(a,b,am,bm){
  const av=metricCounts(a),bv=metricCounts(b);
  return METRIC_NAMES.map(metric=>{
    const ac=av[metric],bc=bv[metric],ap=ratio(ac,a.retained_run_count),bp=ratio(bc,b.retained_run_count),
      ar=ratio(ac,am),br=ratio(bc,bm);
    return {metric,earlier_count:ac,later_count:bc,count_change:bc-ac,
      earlier_share:ap,later_share:bp,share_change:difference(ap,bp),
      earlier_per_minute:ar,later_per_minute:br,per_minute_change:difference(ar,br)};
  });
}
function compareExpectedSpec(a,b){
  const counts=x=>({...Object.fromEntries(L.RUN_STATES.map(k=>['status_'+k,x.expected_spec_status_counts[k]])),
    outcome_reported_true:x.expected_spec_outcome_flag_counts.reported_true,
    outcome_reported_false:x.expected_spec_outcome_flag_counts.reported_false,
    outcome_not_reported:x.expected_spec_outcome_flag_counts.not_reported});
  const av=counts(a),bv=counts(b);
  return Object.keys(av).map(metric=>{
    const ac=av[metric],bc=bv[metric],ap=ratio(ac,a.expected_spec_run_count),bp=ratio(bc,b.expected_spec_run_count);
    return {metric,earlier_count:ac,later_count:bc,count_change:bc-ac,earlier_share:ap,later_share:bp,share_change:difference(ap,bp)};
  });
}
function duplicates(a,b){
  const ids=new Set(a.rows.map(x=>x.run_id)),hashes=new Set(a.rows.map(x=>x.reference.run_sha256));
  return {duplicate_run_id_count:b.rows.filter(x=>ids.has(x.run_id)).length,
    duplicate_run_digest_count:b.rows.filter(x=>hashes.has(x.reference.run_sha256)).length};
}
function classification(a,b,sa,sb,overlap){
  if(a.deployment_id===null&&b.deployment_id===null)return 'both_unmapped';
  if(a.deployment_id!==b.deployment_id||a.expected_reported_spec_sha256!==b.expected_reported_spec_sha256)return 'mapping_changed';
  if(!sa&&!sb)return 'both_not_collected';
  if(!sa)return 'earlier_not_collected';
  if(!sb)return 'later_not_collected';
  if(overlap.duplicate_run_id_count||overlap.duplicate_run_digest_count)return 'duplicate_run_identity';
  return 'compared_retained_reports';
}
function duplicateAcrossMappings(early,late,earlier,later){
  // A deployment may be assigned to different targets in the two reviewed
  // mappings. Preserve collisions without exporting original run identifiers.
  const byDeployment=new Map();
  for(const s of earlier.values())byDeployment.set(s.deployment_id,s);
  const rows=[];
  for(const s of later.values()){
    const prior=byDeployment.get(s.deployment_id);
    if(!prior)continue;
    const overlap=duplicates(prior,s);
    if(overlap.duplicate_run_id_count||overlap.duplicate_run_digest_count)rows.push({
      deployment_id:s.deployment_id,earlier_request_sha256:prior.request_sha256,later_request_sha256:s.request_sha256,...overlap});
  }
  return rows.sort((a,b)=>a.deployment_id<b.deployment_id?-1:a.deployment_id>b.deployment_id?1:0);
}
export async function makeRuntimeComparison(early,earlyPin,earlySnapshots,late,latePin,lateSnapshots,spec,confirmed){
  need(confirmed===true,'Explicit retained runtime window comparison required.');
  await inspectComparisonMappings(early,earlyPin,late,latePin);
  exact(spec,['reviewer_id','review_record_sha256','declared_review_minute'],'comparison review declaration');
  ident(spec.reviewer_id,'opaque reviewer label');pin(spec.review_record_sha256);
  integer(spec.declared_review_minute,late.declared_review_minute,MAX_MINUTE,'declared comparison review minute');
  const a=await inspectSnapshotInventory(early,earlyPin,earlySnapshots),b=await inspectSnapshotInventory(late,latePin,lateSnapshots);
  const am=early.window_before_minute-early.window_from_minute,bm=late.window_before_minute-late.window_from_minute;
  const overlaps=duplicateAcrossMappings(early,late,a.by,b.by),overlapByDep=index(overlaps,x=>x.deployment_id,'duplicate deployment comparison');
  const rows=early.rows.map((x,i)=>{
    const y=late.rows[i],sa=a.by.get(x.request_sha256),sb=b.by.get(y.request_sha256),ea=outcomeSummary(sa),eb=outcomeSummary(sb);
    const overlap=overlapByDep.get(y.deployment_id);
    const same=overlap?.earlier_request_sha256===x.request_sha256&&overlap?.later_request_sha256===y.request_sha256;
    const state=classification(x,y,sa,sb,same?overlap:{duplicate_run_id_count:0,duplicate_run_digest_count:0});
    const compared=state==='compared_retained_reports';
    return {...project(x,lineageFields),state,
      earlier_deployment_id:x.deployment_id,later_deployment_id:y.deployment_id,
      earlier_expected_reported_spec_sha256:x.expected_reported_spec_sha256,later_expected_reported_spec_sha256:y.expected_reported_spec_sha256,
      earlier_unmapped_reason:x.unmapped_reason,later_unmapped_reason:y.unmapped_reason,
      earlier_mapping_review_sha256:x.mapping_review_sha256,later_mapping_review_sha256:y.mapping_review_sha256,
      earlier:ea,later:eb,attached_design_changed:ea&&eb?ea.attached_design_sha256!==eb.attached_design_sha256:null,
      duplicate_run_id_count:same?overlap.duplicate_run_id_count:0,duplicate_run_digest_count:same?overlap.duplicate_run_digest_count:0,
      all_reported_metrics:compared?compareMetrics(ea,eb,am,bm):null,
      expected_spec_metrics:compared?compareExpectedSpec(ea,eb):null,
      business_outcome_verified:false,causal_effect_verified:false};
  });
  const result=await seal(FORMAT,{scope_sha256:early.scope_sha256,fleet_scope_sha256:early.fleet_scope_sha256,
    reviewer_id:spec.reviewer_id,review_record_sha256:spec.review_record_sha256,declared_review_minute:spec.declared_review_minute,
    earlier_window:window(early,earlyPin),later_window:window(late,latePin),
    gap_minutes:late.window_from_minute-early.window_before_minute,equal_window_duration:am===bm,
    selected_target_count:rows.length,earlier_collected_target_count:a.by.size,later_collected_target_count:b.by.size,
    earlier_known_retained_run_count:a.count,later_known_retained_run_count:b.count,
    state_counts:Object.fromEntries(STATES.map(k=>[k,rows.filter(x=>x.state===k).length])),
    rows,cross_window_duplicate_deployments:overlaps,
    all_selected_targets_included:true,unselected_targets_unknown:true,uncollected_run_population_unknown:true,
    no_pooled_rate_across_targets:true,reported_outcomes_are_not_verified_source_outcomes:true,
    denominators_are_retained_reports_not_business_cases:true,window_basis:'reported_run_start_half_open_utc',
    snapshots_not_independently_authenticated:true,declared_time_only:true,...flags()},'comparison_sha256');
  budget(result);return result;
}
export async function verifyRuntimeComparison(v,expected,early,earlyPin,earlySnapshots,late,latePin,lateSnapshots){
  budget(v);await verify(v,expected,FORMAT,'comparison_sha256');
  const rebuilt=await makeRuntimeComparison(early,earlyPin,earlySnapshots,late,latePin,lateSnapshots,
    project(v,['reviewer_id','review_record_sha256','declared_review_minute']),true);
  need(equal(v,rebuilt),'Runtime comparison differs from exact original mapping and retained snapshot populations.');
  return v;
}
