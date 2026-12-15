/* Explicit multi-window collection over the existing local evidence read path.
 * No automatic AI queries, background collection, semantic grouping or uploads.
 * Original raw response text stays intact. The local server reconciles it
 * against the frozen plan before an ordinary packet is installed.
 */
const HEX=/^[a-f0-9]{64}$/,ID=/^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$/,RUN=/^execution:[a-f0-9]{16}$/;
const UTC=/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/;
const ISO=/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d{1,3})?)?(?:Z|[+-]\d\d:\d\d)$/;
const MAX_REQUEST=8*1024*1024,MAX_SOURCE=2*1024*1024,MAX_REPORT=2*1024*1024;
const budgets=[131072,524288,2097152,8388608],enc=new TextEncoder(),bytes=s=>enc.encode(s).byteLength;
export const PURPOSES=['routine_examples','exception_examples','cross_app_handoff_examples','different_actor_examples','reference_examples','uncertain_examples','other'];
export const ACTORS=['human','agent','unknown','any'];
export const STATES=['not_attempted','retrieved','request_refused','network_error','response_too_large','invalid_response','cancelled'];
const FLAGS=['source_authenticity_verified','actual_business_case_identity_verified','actual_population_completeness_verified','representative_sample_verified',
 'cross_bundle_membership_verified','actual_actor_identity_verified','actual_cross_actor_handoff_verified','actual_tenant_or_team_coverage_verified',
 'semantic_correctness_verified','execution_authorized','deployment_verified','company_approval_granted','external_model_invoked',
 'external_sharing_authorized','portfolio_written','knowledge_written'];
const formats={
 freeze:['openworkgraph.implementation-evidence-collection-plan.v1','plan_sha256'],
 inspect:['openworkgraph.implementation-evidence-collection-report.v1','report_sha256'],
 prepare:['openworkgraph.implementation-evidence-collection-result.v1','selection_sha256'],
 author:['openworkgraph.implementation-evidence-collection-authoring.v1','authoring_sha256']
};
const need=(v,m)=>{if(!v)throw Error(m);};
const hex=v=>typeof v==='string'&&HEX.test(v);
const exact=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===k.slice().sort().join('|');
const sameArray=(a,b)=>Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((x,i)=>x===b[i]);
const sameSet=(a,b)=>Array.isArray(a)&&a.length===b.length&&new Set(a).size===b.length&&a.every(x=>b.includes(x));
const by=(a,k)=>new Map(a.map(r=>[r[k],r]));
const words=s=>String(s??'').replaceAll('_',' ');
const int=(x,min=0)=>Number.isSafeInteger(x)&&x>=min;
function canon(v){
 if(Array.isArray(v))return '['+v.map(canon).join(',')+']';
 if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canon(v[k])).join(',')+'}';
 return JSON.stringify(v);
}
const equal=(a,b)=>canon(a)===canon(b);
function validText(v,max,required=true){
 return typeof v==='string'&&v.length<=max&&(!required||!!v.trim())&&!/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(v);
}
export function normalizeWindow(since,until){
 need(typeof since==='string'&&typeof until==='string'&&ISO.test(since)&&ISO.test(until),'Use ISO timestamps with explicit offsets.');
 function parseExact(raw){
  const m=raw.match(/^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)(?::(\d\d)(?:\.(\d{1,3}))?)?(Z|[+-]\d\d:\d\d)$/);
  need(m,'Invalid ISO timestamp.');const [,year,month,day,hour,minute,second='0',fraction='0',zone]=m;
  const y=Number(year),mo=Number(month),d=Number(day),h=Number(hour),mi=Number(minute),s=Number(second),ms=Number(fraction.padEnd(3,'0'));
  need(y>=1&&mo>=1&&mo<=12&&d>=1&&d<=31&&h<=23&&mi<=59&&s<=59,'Invalid calendar timestamp.');
  const local=new Date(0);local.setUTCFullYear(y,mo-1,d);local.setUTCHours(h,mi,s,ms);
  need(local.getUTCFullYear()===y&&local.getUTCMonth()===mo-1&&local.getUTCDate()===d&&local.getUTCHours()===h,'Invalid calendar timestamp.');
  if(zone!=='Z')need(Number(zone.slice(1,3))<=23&&Number(zone.slice(4,6))<=59,'Invalid UTC offset.');
  const v=Date.parse(raw);need(Number.isFinite(v)&&new Date(v).getUTCFullYear()>=1&&new Date(v).getUTCFullYear()<=9999,'Invalid UTC timestamp.');return v;
 }
 const a=parseExact(since),b=parseExact(until);
 need(b>a&&b-a<=7*86400000,'Choose a positive window of at most seven days.');
 return {since:new Date(a).toISOString(),until:new Date(b).toISOString()};
}
export function parseExecutionIds(raw){
 need(typeof raw==='string'&&raw.length<=1024,'Invalid execution selection.');
 const ids=raw.trim().split(/[\s,]+/).filter(Boolean);
 need(ids.length>=1&&ids.length<=12&&ids.every(x=>RUN.test(x))&&new Set(ids).size===ids.length,'Choose one to twelve distinct exact execution IDs.');
 return ids;
}
export function normalizeSpec(spec){
 need(exact(spec,['scope_label','selection_note','windows'])&&validText(spec.scope_label,240)&&validText(spec.selection_note,2000)&&
  Array.isArray(spec.windows)&&spec.windows.length>=1&&spec.windows.length<=8,'Complete the declared collection scope and work windows.');
 const seen=new Set(),requests=new Set();
 const windows=spec.windows.map(w=>{
  need(exact(w,['window_id','since','until','purpose','expected_actor','execution_ids','selection_note'])&&typeof w.window_id==='string'&&ID.test(w.window_id)&&!seen.has(w.window_id)&&
   PURPOSES.includes(w.purpose)&&ACTORS.includes(w.expected_actor)&&validText(w.selection_note,1000)&&Array.isArray(w.execution_ids),
   'Invalid or duplicate collection window.');
  const dates=normalizeWindow(w.since,w.until),ids=parseExecutionIds(w.execution_ids.join('\n'));
  need(sameArray(ids,w.execution_ids),'Exact execution ID list differs.');
  const key=dates.since+'|'+dates.until+'|'+ids.slice().sort().join(',');
  need(!requests.has(key),'Repeated identical retrieval request. Retain one window.');
  seen.add(w.window_id);requests.add(key);
  return {...w,...dates,execution_ids:ids};
 });
 return {...spec,windows};
}
export function inspectResponse(response,op){
 const [format,pin]=formats[op]??[];
 need(format&&response?.format==='openworkgraph.implementation-evidence-collection-response.v1'&&response.operation===op&&
  response.execution_authorized===false&&response.external_sharing_authorized===false&&response.external_model_invoked===false&&response.portfolio_written===false&&
  hex(response.artifact_sha256)&&hex(response.plan_sha256)&&typeof response.artifact_json==='string'&&bytes(response.artifact_json)<=(op==='author'?12*1024*1024:MAX_REPORT),
  'Unexpected local evidence collection response.');
 const v=JSON.parse(response.artifact_json);
 need(v?.format===format&&v[pin]===response.artifact_sha256&&(op==='author'?v.original_collection_plan_sha256:v.plan_sha256)===response.plan_sha256&&FLAGS.every(k=>v[k]===false),
  'Unexpected collection artifact or authority declaration.');
 return {value:v,raw:response.artifact_json,packet:response.packet_preview??null};
}
export function inspectPlan(v,spec){
 const s=normalizeSpec(spec);
 need(v.scope_label===s.scope_label&&v.selection_note===s.selection_note&&equal(v.windows,s.windows)&&v.window_count===s.windows.length&&
  v.requested_execution_occurrence_count===s.windows.reduce((n,w)=>n+w.execution_ids.length,0)&&
  v.distinct_requested_execution_id_count===new Set(s.windows.flatMap(w=>w.execution_ids)).size&&
  v.max_events_per_run===100&&v.source_event_limit===25000&&v.max_original_source_bytes===MAX_SOURCE&&v.max_total_original_source_bytes===MAX_REQUEST&&
  v.selection_purposes_are_human_declarations===true&&v.no_collection_performed_by_plan===true,'Frozen collection plan differs.');
 const overlaps=[];
 for(let i=0;i<s.windows.length;i++)for(const b of s.windows.slice(i+1)){
  const a=s.windows[i],repeated=a.execution_ids.filter(x=>b.execution_ids.includes(x)).sort(),time=a.since<b.until&&b.since<a.until;
  if(repeated.length||time)overlaps.push({left_window_id:a.window_id,right_window_id:b.window_id,declared_time_windows_overlap:time,repeated_requested_execution_ids:repeated});
 }
 need(equal(v.requested_overlaps,overlaps),'Frozen requested overlap inventory differs.');
 return v;
}
export function readTemplate(plan){
 return plan.windows.map(w=>({window_id:w.window_id,state:'not_attempted',source_json:null,failure_note:'No retrieval attempted for this frozen window.'}));
}
export function evidenceQuery(w){
 return {since:w.since,until:w.until,execution_ids:w.execution_ids.join(','),source_event_limit:'25000',
  max_runs:String(w.execution_ids.length),max_events_per_run:'100',include_canonical_evidence:'true'};
}
function requireWindow(w){
 need(w&&UTC.test(w.since)&&UTC.test(w.until)&&w.since<w.until&&Array.isArray(w.execution_ids)&&w.execution_ids.length>=1&&
  w.execution_ids.length<=12&&w.execution_ids.every(x=>RUN.test(x))&&new Set(w.execution_ids).size===w.execution_ids.length,'Invalid frozen window.');
}
export function inspectOriginal(raw,w){
 requireWindow(w);
 need(typeof raw==='string'&&bytes(raw)>0&&bytes(raw)<=MAX_SOURCE,'Original response exceeds individual source budget.');
 const v=JSON.parse(raw),p=v?.provenance,s=v?.selector,ids=w.execution_ids;
 need(v?.format==='openworkgraph.workflow-evidence.v1'&&v.canonical_evidence_included===true&&s?.selection_mode==='explicit_executions'&&
  s.family_selection_is_ground_truth===false&&s.selected_execution_count===ids.length&&sameSet(s.execution_ids,ids)&&
  p?.source==='canonical_local_event_store'&&equal(p.requested_window,{since:w.since,until:w.until})&&sameSet(p.selected_execution_ids,ids)&&
  typeof p.source_limit_reached==='boolean'&&Array.isArray(v.executions)&&sameSet(v.executions.map(r=>r?.execution_id),ids)&&
  Array.isArray(v.canonical_evidence)&&sameSet(v.canonical_evidence.map(r=>r?.execution_id),ids),'Returned evidence does not match every exact frozen execution and window.');
 const summaries=by(v.executions,'execution_id'),rows=[],counts={source_limit_reached:Number(p.source_limit_reached),truncated_execution:0,empty_execution:0,unverified_membership:0};
 for(const r of v.canonical_evidence){
  need(Array.isArray(r.events)&&r.events.length<=100&&int(r.observed_event_count)&&r.returned_event_count===r.events.length&&r.observed_event_count>=r.events.length&&
   r.events_truncated===(r.observed_event_count>r.events.length),'Unexpected canonical event coverage.');
  const refs=r.events.map(e=>e?.event_ref);
  need(refs.every(x=>typeof x==='string'&&/^event:[a-f0-9]{16}$/.test(x))&&new Set(refs).size===refs.length,'Invalid original event reference population.');
  const actor=summaries.get(r.execution_id).actor_kind,reported=['human','agent'].includes(actor)?actor:'unknown';
  rows.push({execution_id:r.execution_id,reported_actor:reported,expected_actor_matches_report:w.expected_actor==='any'?null:w.expected_actor===reported,
   observed_event_count:r.observed_event_count,returned_event_count:r.events.length,events_truncated:r.events_truncated,
   producer_reported_membership_verified:r.event_membership_verified===true,event_refs:refs});
  counts.truncated_execution+=Number(r.events_truncated);counts.empty_execution+=Number(!r.events.length);counts.unverified_membership+=Number(r.event_membership_verified!==true);
 }
 return {rows,counts,events:rows.reduce((n,r)=>n+r.returned_event_count,0),rawBytes:bytes(raw)};
}
export function inspectReport(v,plan,reads){
 need(v.plan_sha256===plan.plan_sha256&&v.all_planned_reads_have_disposition===true&&v.missing_or_refused_read_is_not_absent_work===true&&
  v.raw_observed_payloads_in_report===false&&v.report_is_not_atomic_store_snapshot===true&&v.human_review_required===true&&
  Array.isArray(v.window_rows)&&v.window_rows.length===plan.windows.length&&Array.isArray(reads)&&reads.length===plan.windows.length,'Unexpected collection inspection lineage.');
 const m=by(reads,'window_id'),stateCounts=Object.fromEntries(STATES.map(k=>[k,0]));
 let eventCount=0,runCount=0,rawBytes=0,mismatches=0;
 const gaps={source_limit_reached:0,truncated_execution:0,empty_execution:0,unverified_membership:0},actors={human:0,agent:0,unknown:0};
 const runRefs=new Map(),eventRefs=new Map(),sourceGroups=new Map();
 for(const [i,r] of v.window_rows.entries()){
  const w=plan.windows[i],d=m.get(w.window_id);
  need(d&&r.window_id===w.window_id&&r.state===d.state&&STATES.includes(r.state)&&r.declared_failure_note===d.failure_note&&
   r.purpose===w.purpose&&r.expected_actor===w.expected_actor&&r.requested_execution_occurrence_count===w.execution_ids.length,'Collection read disposition differs.');
  stateCounts[r.state]++;
  if(r.state!=='retrieved'){need(r.retained_source===null&&d.source_json===null,'Unexpected retained failed read source.');continue;}
  const x=inspectOriginal(d.source_json,w),s=r.retained_source;
  need(s&&hex(s.original_source_raw_sha256)&&hex(s.original_source_canonical_sha256)&&s.original_source_utf8_bytes===x.rawBytes&&
   s.selected_execution_occurrence_count===x.rows.length&&s.selected_event_occurrence_count===x.events&&equal(s.coverage_gap_counts,x.counts)&&
   s.source_limit_reached===(x.counts.source_limit_reached===1)&&Array.isArray(s.execution_rows)&&s.execution_rows.length===x.rows.length,
   'Retained exact source inspection differs.');
  const perActor={human:0,agent:0,unknown:0};let mismatch=0;
  for(const [j,z] of s.execution_rows.entries()){
   const q=x.rows[j],{events,...body}=z,{event_refs,...expected}=q;
   need(equal(body,expected)&&Array.isArray(events)&&sameArray(events.map(e=>e.event_ref),event_refs)&&events.every(e=>hex(e.selected_payload_sha256)),
    'Selected run or event occurrence inventory differs.');
   perActor[z.reported_actor]++;mismatch+=Number(z.expected_actor_matches_report===false);
   if(!runRefs.has(z.execution_id))runRefs.set(z.execution_id,[]);
   runRefs.get(z.execution_id).push({window_id:w.window_id,reported_actor:z.reported_actor});
   for(const e of events){
    const key=z.execution_id+'/'+e.event_ref;if(!eventRefs.has(key))eventRefs.set(key,[]);
    eventRefs.get(key).push({window_id:w.window_id,selected_payload_sha256:e.selected_payload_sha256});
   }
  }
  need(equal(s.reported_actor_counts,perActor)&&s.actor_mismatch_occurrence_count===mismatch,'Retained actor denominator differs.');
  if(!sourceGroups.has(s.original_source_canonical_sha256))sourceGroups.set(s.original_source_canonical_sha256,[]);
  sourceGroups.get(s.original_source_canonical_sha256).push(w.window_id);
  rawBytes+=x.rawBytes;eventCount+=x.events;runCount+=x.rows.length;mismatches+=mismatch;
  for(const k of Object.keys(gaps))gaps[k]+=x.counts[k];for(const k of Object.keys(actors))actors[k]+=perActor[k];
 }
 const c=v.counts;
 need(c?.window_count===plan.windows.length&&equal(c.state_counts,stateCounts)&&c.requested_execution_occurrence_count===plan.requested_execution_occurrence_count&&
  c.retained_execution_occurrence_count===runCount&&c.retained_event_occurrence_count===eventCount&&c.retained_original_utf8_bytes===rawBytes&&
  c.actor_mismatch_occurrence_count===mismatches&&equal(c.coverage_gap_counts,gaps)&&equal(c.reported_actor_counts,actors)&&
  equal(c.declared_purpose_counts,Object.fromEntries(PURPOSES.map(k=>[k,plan.windows.filter(w=>w.purpose===k).length]))),'Collection denominator differs.');
 const repeatedRuns=[...runRefs.entries()].filter(([,v])=>v.length>1).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([execution_id,occurrences])=>({execution_id,occurrences}));
 const repeatedEvents=[...eventRefs.entries()].filter(([,v])=>v.length>1).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([key,occurrences])=>{
  const [execution_id,event_ref]=key.split('/');return {execution_id,event_ref,occurrences,
   reported_payload_state:new Set(occurrences.map(x=>x.selected_payload_sha256)).size===1?'same_selected_payload':'different_selected_payload'};
 });
 const repeatedSources=[...sourceGroups.entries()].filter(([,v])=>v.length>1).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([source_sha256,window_ids])=>({source_sha256,window_ids}));
 need(v.overlap?.distinct_reported_execution_ids===runRefs.size&&v.overlap.distinct_reported_run_event_reference_pairs===eventRefs.size&&
  equal(v.overlap.repeated_execution_reference_groups,repeatedRuns)&&equal(v.overlap.repeated_run_event_reference_groups,repeatedEvents)&&
  equal(v.overlap.repeated_canonical_source_groups,repeatedSources)&&v.overlap.repeated_references_are_not_verified_same_work===true&&
  v.overlap.duplicate_occurrences_not_silently_removed===true,'Collection overlap inventory differs.');
 return v;
}
export function inspectSelection(v,packet,plan,report,spec){
 need(v.plan_sha256===plan.plan_sha256&&v.report_sha256===report.report_sha256&&v.max_packet_bytes===spec.max_packet_bytes&&
  sameArray(v.included_window_ids,spec.included_window_ids)&&v.omission_note===spec.omission_note&&
  v.omissions_reviewed_declared===spec.confirm_omissions_reviewed&&v.actor_mismatches_reviewed_declared===spec.confirm_actor_mismatches_reviewed&&
  v.repeated_references_reviewed_declared===spec.confirm_repeated_references_reviewed&&v.all_selected_canonical_event_occurrences_preserved===true&&
  v.no_silent_sampling_performed===true&&v.ordinary_proposal_review_required===true&&v.human_review_required===true,'Exact packet selection differs.');
 const selected=report.window_rows.filter(r=>spec.included_window_ids.includes(r.window_id)),excluded=report.window_rows.filter(r=>!spec.included_window_ids.includes(r.window_id));
 need(selected.length===spec.included_window_ids.length&&selected.every(r=>r.state==='retrieved')&&sameArray(selected.map(r=>r.window_id),spec.included_window_ids)&&
  v.all_planned_windows_included===!excluded.length&&equal(v.excluded_window_rows,excluded.map(r=>({window_id:r.window_id,state:r.state,purpose:r.purpose,requested_execution_occurrence_count:r.requested_execution_occurrence_count}))),
  'Excluded or included frozen window population differs.');
 const count=selected.reduce((n,r)=>n+r.retained_source.selected_event_occurrence_count,0);
 const gaps=selected.reduce((n,r)=>n+Object.values(r.retained_source.coverage_gap_counts).reduce((a,b)=>a+b,0),0);
 need(packet?.format==='openworkgraph.ai-implementation-packet-preview.v1'&&packet.packet_sha256===v.packet_sha256&&hex(v.packet_sha256)&&
  packet.execution_authorized===false&&packet.external_model_invoked===false&&packet.external_sharing_authorized===false&&
  packet.source_count===selected.length&&packet.max_packet_bytes===spec.max_packet_bytes&&packet.event_count===count&&packet.coverage_gap_count===gaps&&
  v.selected_counts?.retained_event_occurrence_count===count&&typeof packet.packet_json==='string'&&bytes(packet.packet_json)===packet.packet_bytes&&
  packet.packet_bytes<=spec.max_packet_bytes,'Ordinary packet selected denominator differs.');
 const body=JSON.parse(packet.packet_json);
 need(body.packet_sha256===v.packet_sha256&&Array.isArray(body.bundles)&&body.bundles.length===selected.length&&Array.isArray(v.included_source_lineage)&&v.included_source_lineage.length===selected.length,
  'Ordinary packet lineage differs.');
 for(const [i,row] of selected.entries()){
  const s=row.retained_source,b=body.bundles[i],x=v.included_source_lineage[i];
  need(b.ref==='b'+(i+1)&&b.source_sha256===s.original_source_canonical_sha256&&x.window_id===row.window_id&&x.packet_bundle_ref===b.ref&&
   x.original_source_canonical_sha256===b.source_sha256&&x.original_source_raw_sha256===s.original_source_raw_sha256,'Selected source order or digest differs.');
 }
 return v;
}
export function inspectAuthoring(v,plan,report,receipt,packet,options){
 const repr=options.representation,include=options.include_declared_notes;
 need(['original','compact'].includes(repr)&&typeof include==='boolean'&&v.original_collection_plan_sha256===plan.plan_sha256&&
  v.original_collection_report_sha256===report.report_sha256&&v.original_collection_selection_sha256===receipt.selection_sha256&&
  v.packet_sha256===packet.packet_sha256&&v.representation===repr&&v.original_evidence_occurrence_count===packet.event_count&&
  v.original_evidence_coverage_gap_count===packet.coverage_gap_count&&v.original_packet_citations_required===true&&v.no_silent_sampling_performed===true&&
  v.selected_original_payloads_may_contain_sensitive_data===true&&v.context_does_not_authenticate_selected_source===true&&
  v.token_savings_verified===false&&v.model_quality_equivalence_verified===false&&v.human_review_required===true,'Collection authoring lineage differs.');
 const expected=repr==='original'?packet:packet.compact_download,representationPin=repr==='original'?packet.packet_sha256:packet.compaction?.compact_sha256;
 need(expected&&v.representation_sha256===representationPin&&v.packet_json===expected.packet_json&&bytes(v.packet_json)===v.packet_utf8_bytes&&
  typeof v.instructions==='string'&&v.instructions.startsWith(expected.instructions+'\n')&&v.instructions.length<=24000,
  'Exact original or compact authoring representation differs.');
 const c=v.collection_context,counts=receipt.selected_counts,all=report.counts,selected=report.window_rows.filter(r=>receipt.included_window_ids.includes(r.window_id)),
  excluded=report.window_rows.filter(r=>!receipt.included_window_ids.includes(r.window_id));
 need(c?.format==='openworkgraph.implementation-evidence-collection-context.v1'&&hex(c.context_sha256)&&v.collection_context_sha256===c.context_sha256&&
  FLAGS.every(k=>c[k]===false)&&c.original_collection_plan_sha256===plan.plan_sha256&&c.original_collection_report_sha256===report.report_sha256&&
  c.original_collection_selection_sha256===receipt.selection_sha256&&c.packet_sha256===packet.packet_sha256&&
  c.planned_window_count===plan.window_count&&c.planned_requested_execution_occurrence_count===plan.requested_execution_occurrence_count&&
  c.retained_window_count_before_selection===all.state_counts.retrieved&&c.selected_window_count===selected.length&&
  c.selected_requested_execution_occurrence_count===counts.requested_execution_occurrence_count&&
  c.selected_retained_execution_occurrence_count===counts.retained_execution_occurrence_count&&c.selected_retained_event_occurrence_count===packet.event_count&&
  equal(c.selected_reported_actor_counts,counts.reported_actor_counts)&&c.selected_reported_actor_mismatch_occurrence_count===counts.actor_mismatch_occurrence_count&&
  equal(c.selected_coverage_gap_counts,counts.coverage_gap_counts)&&equal(c.selected_declared_purpose_counts,counts.declared_purpose_counts),
  'Selected collection context denominator differs.');
 const summaries=selected.map((r,i)=>{
  const s=r.retained_source;return {packet_bundle_ref:'b'+(i+1),declared_purpose:r.purpose,expected_reported_actor:r.expected_actor,
   requested_execution_occurrence_count:r.requested_execution_occurrence_count,retained_execution_occurrence_count:s.selected_execution_occurrence_count,
   retained_event_occurrence_count:s.selected_event_occurrence_count,reported_actor_counts:s.reported_actor_counts,
   reported_actor_mismatch_occurrence_count:s.actor_mismatch_occurrence_count,coverage_gap_counts:s.coverage_gap_counts,
   producer_reported_source_limit_reached:s.source_limit_reached};
 });
 need(equal(c.selected_bundle_context,summaries),'Selected bundle scope differs.');
 const retrieved=excluded.filter(r=>r.state==='retrieved'),stateCounts=Object.fromEntries(STATES.map(k=>[k,excluded.filter(r=>r.state===k).length])),
  purposeCounts=Object.fromEntries(PURPOSES.map(k=>[k,excluded.filter(r=>r.purpose===k).length]));
 const cells=[];
 for(const purpose of PURPOSES)for(const state of STATES){
  const count=excluded.filter(r=>r.purpose===purpose&&r.state===state).length;
  if(count)cells.push({declared_purpose:purpose,read_state:state,window_count:count});
 }
 const omission={omitted_planned_window_count:excluded.length,omitted_requested_execution_occurrence_count:excluded.reduce((n,r)=>n+r.requested_execution_occurrence_count,0),
  omitted_retrieved_window_count:retrieved.length,omitted_unretained_window_count:excluded.length-retrieved.length,
  omitted_retrieved_execution_occurrence_count:retrieved.reduce((n,r)=>n+r.retained_source.selected_execution_occurrence_count,0),
  omitted_retrieved_event_occurrence_count:retrieved.reduce((n,r)=>n+r.retained_source.selected_event_occurrence_count,0),
  omitted_window_state_counts:stateCounts,omitted_declared_purpose_counts:purposeCounts,omitted_purpose_state_cells:cells,missing_or_omitted_windows_not_absent_work:true};
 need(equal(c.omitted_scope_summary,omission),'Omitted scope denominator differs.');
 const o=receipt.selected_overlap,runs=o.repeated_execution_reference_groups,events=o.repeated_run_event_reference_groups;
 const overlap={distinct_reported_execution_ids:o.distinct_reported_execution_ids,distinct_reported_run_event_reference_pairs:o.distinct_reported_run_event_reference_pairs,
  repeated_reported_execution_reference_group_count:runs.length,repeated_reported_run_event_reference_group_count:events.length,
  same_selected_payload_reference_group_count:events.filter(r=>r.reported_payload_state==='same_selected_payload').length,
  different_selected_payload_reference_group_count:events.filter(r=>r.reported_payload_state==='different_selected_payload').length,
  repeated_reported_execution_occurrence_count:runs.reduce((n,r)=>n+r.occurrences.length,0),
  repeated_reported_event_occurrence_count:events.reduce((n,r)=>n+r.occurrences.length,0),repeated_reference_does_not_establish_same_business_case:true,
  occurrences_not_deduplicated:true};
 need(equal(c.selected_repeated_reference_summary,overlap),'Repeated reference context differs.');
 const notes=include?{declared_collection_scope_label:plan.scope_label,declared_selection_rationale:plan.selection_note,declared_omission_explanation:receipt.omission_note}:null;
 need(c.declared_notes_included_by_explicit_selection===include&&equal(c.declared_notes,notes)&&
  c.original_private_plan_and_report_not_attached===true&&c.excluded_window_identifiers_not_included_in_structured_fields===true&&
  c.excluded_execution_identifiers_not_included_in_structured_fields===true&&c.excluded_original_payloads_not_attached===true&&
  c.raw_failure_notes_not_attached===true&&c.selection_note_redaction_verified===false&&c.selected_bundle_purpose_is_declaration_only===true&&
  c.coverage_context_not_citable_observed_evidence===true&&c.human_review_required===true,'Collection authoring note or private data scope differs.');
 const keys=['format','context_sha256','original_collection_plan_sha256','original_collection_report_sha256','original_collection_selection_sha256','packet_sha256',
  'planned_window_count','planned_requested_execution_occurrence_count','retained_window_count_before_selection','selected_window_count','selected_requested_execution_occurrence_count',
  'selected_retained_execution_occurrence_count','selected_retained_event_occurrence_count','selected_reported_actor_counts','selected_reported_actor_mismatch_occurrence_count',
  'selected_coverage_gap_counts','selected_declared_purpose_counts','selected_bundle_context','omitted_scope_summary','selected_repeated_reference_summary','declared_notes',
  'declared_notes_included_by_explicit_selection','original_private_plan_and_report_not_attached','excluded_window_identifiers_not_included_in_structured_fields',
  'excluded_execution_identifiers_not_included_in_structured_fields','excluded_original_payloads_not_attached','raw_failure_notes_not_attached',
  'selection_note_redaction_verified','selected_bundle_purpose_is_declaration_only','coverage_context_not_citable_observed_evidence','human_review_required',...FLAGS];
 need(exact(c,keys),'Unexpected private fields in collection authoring context.');
 return v;
}
class ReadError extends Error{constructor(state,message){super(message);this.state=state;}}
export async function boundedRead(path,query,{fetcher=fetch,ready=window.__owgAuthReady,signal}={}){
 await ready;
 let response;
 try{response=await fetcher(path+'?'+new URLSearchParams(query),{cache:'no-store',signal});}
 catch(e){throw new ReadError(signal?.aborted?'cancelled':'network_error',signal?.aborted?'Read cancelled.':'Local evidence request failed.');}
 if(!response.ok)throw new ReadError('request_refused','Local evidence read refused (HTTP '+response.status+').');
 if(!response.body)throw new ReadError('invalid_response','No original local response body.');
 const reader=response.body.getReader(),decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
 let total=0,text='';
 try{
  while(true){
   let part;try{part=await reader.read();}catch(e){throw new ReadError(signal?.aborted?'cancelled':'network_error','Local evidence response interrupted.');}
   if(part.done)break;
   total+=part.value.byteLength;if(total>MAX_SOURCE){await reader.cancel();throw new ReadError('response_too_large','Original response exceeds 2 MiB. Narrow this window.');}
   try{text+=decoder.decode(part.value,{stream:true});}catch{await reader.cancel();throw new ReadError('invalid_response','Invalid original UTF-8 response.');}
  }
  try{text+=decoder.decode();}catch{throw new ReadError('invalid_response','Invalid original UTF-8 response.');}
 }finally{reader.releaseLock();}
 if(!total||bytes(text)!==total)throw new ReadError('invalid_response','Original response bytes could not be preserved.');
 return text;
}
export async function retrieveWindow(w,options={}){
 try{
  const raw=await boundedRead('/v1/workflow-evidence',evidenceQuery(w),options);
  try{inspectOriginal(raw,w);}catch{throw new ReadError('invalid_response','Returned evidence does not match exact frozen execution selection.');}
  return {window_id:w.window_id,state:'retrieved',source_json:raw,failure_note:null};
 }catch(e){
  const known=e instanceof ReadError&&STATES.includes(e.state)&&e.state!=='retrieved';
  return {window_id:w.window_id,state:known?e.state:'network_error',source_json:null,
   failure_note:known?String(e.message).slice(0,1000):'Local read did not return exact selected evidence.'};
 }
}
export function inspectCandidates(raw,w){
 const v=JSON.parse(raw);
 need(v?.format==='openworkgraph.workflow-evidence.v1'&&v.authoritative===false&&v.family_grouping_is_navigation_only===true&&
  equal(v.requested_window,{since:w.since,until:w.until})&&typeof v.source_limit_reached==='boolean'&&Array.isArray(v.families)&&
  v.families.length<=20&&v.families_returned===v.families.length&&int(v.families_total,v.families.length),'Unexpected local candidate navigation response.');
 const seen=new Set(),rows=[];
 for(const f of v.families){
  need(f?.family_is_ground_truth===false&&typeof f.family_key==='string'&&f.family_key.length<=200&&Array.isArray(f.executions)&&
   f.executions.length<=12&&int(f.execution_count,f.executions.length),'Unexpected candidate family.');
  for(const x of f.executions){
   need(typeof x?.execution_id==='string'&&RUN.test(x.execution_id),'Invalid candidate execution identity.');
   if(seen.has(x.execution_id))continue;seen.add(x.execution_id);
   rows.push({execution_id:x.execution_id,actor_kind:['human','agent'].includes(x.actor_kind)?x.actor_kind:'unknown',
    started_at:typeof x.started_at==='string'?x.started_at.slice(0,100):null,family_key:f.family_key});
  }
 }
 return {rows,families_returned:v.families_returned,families_total:v.families_total,source_limit_reached:v.source_limit_reached};
}
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
const button=t=>{const n=el('button',t);n.type='button';return n;};
const field=(label,n)=>{const l=el('label',label+' ');l.style.display='block';l.style.margin='.4rem 0';if(n.tagName==='SELECT')n.setAttribute('aria-label',label);l.append(n);return l;};
const input=(max,placeholder='')=>{const n=el('input');n.maxLength=max;n.placeholder=placeholder;return n;};
const area=(max,placeholder='')=>{const n=el('textarea');n.maxLength=max;n.rows=3;n.style.width='100%';n.placeholder=placeholder;return n;};
const check=()=>{const n=el('input');n.type='checkbox';return n;};
const file=()=>{const n=el('input');n.type='file';n.accept='.json,application/json';return n;};
function select(values,initial){const n=el('select');for(const [v,t] of values){const o=el('option',t);o.value=v;n.append(o);}n.value=initial;return n;}
function pre(v){const n=el('pre',typeof v==='string'?v:JSON.stringify(v,null,2));n.style.whiteSpace='pre-wrap';n.style.overflowWrap='anywhere';return n;}
function details(label,body){const n=el('details');n.append(el('summary',label),body);return n;}
function table(headers,rows){
 const t=el('table');t.style.width='100%';t.style.overflowWrap='anywhere';
 const h=el('thead'),hr=el('tr');for(const x of headers){const n=el('th',x);n.scope='col';hr.append(n);}h.append(hr);t.append(h);
 const body=el('tbody');for(const row of rows){const tr=el('tr');for(const x of row)tr.append(el('td',x));body.append(tr);}t.append(body);return t;
}
async function fileText(f,max=MAX_SOURCE){
 need(f&&int(f.size,1)&&f.size<=max,'Choose bounded exact original JSON.');
 const b=await f.arrayBuffer();need(b.byteLength===f.size,'Selected file changed.');
 const s=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(b);
 need(bytes(s)===f.size,'Selected bytes could not be preserved.');return s;
}
export function mountEvidenceCollection(host,{getBusy,lock,post,download,onApply,canApplyFresh,onApplyFresh,readOptions,checkpointModule}){
 const root=el('details');root.id='owgImplementationEvidenceCollection';root.append(el('summary','Collect selected work across multiple windows'));
 const msg=el('p','Declare your sample and select exact executions. No source read occurs until you request it.');
 msg.setAttribute('role','status');msg.setAttribute('aria-live','polite');
 const scope=input(240,'Team or workflow scope label'),rationale=area(2000,'Why these examples, including missing coverage'),
  windowsHost=el('div'),add=button('Add planned work window'),freezeConsent=check(),freeze=button('Freeze exact multi-window collection plan'),
  savePlan=button('Download frozen collection plan'),planFile=file(),planPin=input(64,'Independent plan SHA-256'),planConsent=check(),restorePlan=button('Restore exact collection plan'),
  resetConsent=check(),resetPlan=button('Discard retained reads and edit collection plan'),
  planHost=el('div'),readHost=el('div'),readAllConsent=check(),readAll=button('Retrieve outstanding planned windows'),cancel=button('Cancel outstanding retrieval'),
  inspectConsent=check(),inspect=button('Inspect all planned read dispositions'),reportHost=el('div'),saveReport=button('Download exact collection inspection'),
  selectionHost=el('div'),omission=area(2000,'Explain all omitted or unsuccessful windows'),omissionConsent=check(),actorConsent=check(),repeatConsent=check(),
  budget=select(budgets.map((n,i)=>[String(n),['128 KiB','512 KiB','2 MiB','8 MiB'][i]]),'524288'),
  prepareConsent=check(),prepare=button('Prepare ordinary packet from selected collection'),selectionOutput=el('div'),saveReceipt=button('Download selected collection receipt'),
  authorRepresentation=select([['original','Original evidence'],['compact','Exact reversible compact evidence']],'original'),
  authorNotes=check(),authorConsent=check(),author=button('Prepare collection-aware external AI authoring handoff'),authorHost=el('div'),
  saveAuthor=button('Download collection-aware external AI handoff'),saveContext=button('Download selected collection context only'),
  applyConsent=check(),apply=button('Use exact selected collection in proposal editor'),
  freshConsent=check(),applyFresh=button('Use exact selected collection as fresh revision evidence'),
  checkpointConsent=check(),saveCheckpoint=button('Download private collection checkpoint'),
  checkpointFile=file(),checkpointPin=input(64,'Independent checkpoint SHA-256'),restoreConsent=check(),restoreCheckpoint=button('Restore private collection checkpoint');
 let drafts=[],counter=0,plan=null,reads=[],report=null,selected=new Set(),receipt=null,authored=null,busy=false,epoch=0,controller=null,disposed=false;
 const alive=()=>!disposed&&root.isConnected;
 const ready=()=>alive()&&!busy&&!getBusy();
 const save=(name,x)=>download(name,'application/json',x.raw);
 const checkpointCore={STATES,inspectPlan,inspectOriginal,inspectReport,inspectSelection};
 function invalidateCheckpointConsent(){checkpointConsent.checked=false;}
 function invalidateAuthoring(){authored=null;authorConsent.checked=false;authorHost.replaceChildren();}
 function invalidateSelection(){
  invalidateCheckpointConsent();receipt=null;prepareConsent.checked=applyConsent.checked=freshConsent.checked=false;selectionOutput.replaceChildren();
  authorRepresentation.value='original';authorNotes.checked=false;invalidateAuthoring();
 }
 function invalidateReport(){
  report=null;selected.clear();inspectConsent.checked=omissionConsent.checked=actorConsent.checked=repeatConsent.checked=false;
  omission.value='';reportHost.replaceChildren();selectionHost.replaceChildren();invalidateSelection();
 }
 function invalidatePlan(){
  epoch++;plan=null;reads=[];readAllConsent.checked=freezeConsent.checked=false;planHost.replaceChildren();readHost.replaceChildren();invalidateReport();
 }
 function changed(){invalidatePlan();refresh();}
 function blank(){
  let key;do{key='window-'+(++counter);}while(drafts.some(w=>w.window_id===key));
  return {window_id:key,since:'',until:'',purpose:'routine_examples',expected_actor:'any',execution_ids:'',selection_note:''};
 }
 function spec(){
  return normalizeSpec({scope_label:scope.value,selection_note:rationale.value,
   windows:drafts.map(w=>({...w,...normalizeWindow(w.since,w.until),execution_ids:parseExecutionIds(w.execution_ids)}))});
 }
 function refresh(){
  if(!alive())return;
  const ok=ready(),editable=ok&&!plan;scope.disabled=rationale.disabled=!editable;add.disabled=!editable||drafts.length>=8;
  for(const n of windowsHost.querySelectorAll('input,textarea,select,button'))n.disabled=!editable||n.dataset.disabled==='true';
  let valid=false;try{spec();valid=true;}catch{}
  freezeConsent.disabled=!editable||!valid;freeze.disabled=freezeConsent.disabled||!freezeConsent.checked;savePlan.disabled=!ok||!plan;
  resetConsent.disabled=!ok||!plan;resetPlan.disabled=resetConsent.disabled||!resetConsent.checked;
  planFile.disabled=planPin.disabled=planConsent.disabled=!ok;restorePlan.disabled=!ok||!planFile.files?.[0]||!hex(planPin.value.trim())||!planConsent.checked;
  readAllConsent.disabled=!ok||!plan||!reads.some(r=>r.state!=='retrieved');
  readAll.disabled=readAllConsent.disabled||!readAllConsent.checked;cancel.disabled=!busy||!controller;
  for(const n of readHost.querySelectorAll('input,button'))n.disabled=!ok||n.dataset.disabled==='true';
  inspectConsent.disabled=!ok||!plan;inspect.disabled=inspectConsent.disabled||!inspectConsent.checked;
  saveReport.disabled=!ok||!report;
  for(const n of selectionHost.querySelectorAll('input'))n.disabled=!ok||n.dataset.disabled==='true';
  omission.disabled=omissionConsent.disabled=actorConsent.disabled=repeatConsent.disabled=budget.disabled=!ok||!report;
  const info=selectionInfo();
  prepareConsent.disabled=!ok||!report||!selected.size||
   (info.excluded>0&&(!validText(omission.value,2000)||!omissionConsent.checked))||
   (info.mismatch>0&&!actorConsent.checked)||(info.repeated&&!repeatConsent.checked)||info.duplicateSource;
  prepare.disabled=prepareConsent.disabled||!prepareConsent.checked;
  saveReceipt.disabled=!ok||!receipt;applyConsent.disabled=!ok||!receipt;apply.disabled=applyConsent.disabled||!applyConsent.checked||typeof onApply!=='function';
  authorRepresentation.disabled=authorNotes.disabled=authorConsent.disabled=!ok||!receipt;
  const compact=authorRepresentation.querySelector('option[value="compact"]');compact.disabled=!receipt?.packet?.compact_download;
  author.disabled=!ok||!receipt||!authorConsent.checked||(authorRepresentation.value==='compact'&&!receipt.packet.compact_download);
  saveAuthor.disabled=saveContext.disabled=!ok||!authored;
  freshConsent.disabled=!ok||!receipt||typeof canApplyFresh!=='function'||!canApplyFresh(receipt.packet);
  applyFresh.disabled=freshConsent.disabled||!freshConsent.checked||typeof onApplyFresh!=='function';
  checkpointConsent.disabled=!ok||!plan||!checkpointModule;saveCheckpoint.disabled=checkpointConsent.disabled||!checkpointConsent.checked;
  checkpointFile.disabled=checkpointPin.disabled=restoreConsent.disabled=!ok||!checkpointModule;
  restoreCheckpoint.disabled=restoreConsent.disabled||!checkpointFile.files?.[0]||!hex(checkpointPin.value.trim())||!restoreConsent.checked;
 }
 function selectionInfo(){
  if(!report)return {excluded:0,mismatch:0,repeated:false,duplicateSource:false};
  const v=report.value,rows=v.window_rows.filter(r=>selected.has(r.window_id)),seen=new Set();let repeated=false;
  for(const r of rows)for(const e of r.retained_source.execution_rows){if(seen.has(e.execution_id))repeated=true;seen.add(e.execution_id);}
  return {excluded:v.window_rows.length-rows.length,mismatch:rows.reduce((n,r)=>n+r.retained_source.actor_mismatch_occurrence_count,0),repeated,
   duplicateSource:new Set(rows.map(r=>r.retained_source.original_source_canonical_sha256)).size!==rows.length};
 }
 function drawWindows(){
  windowsHost.replaceChildren();
  for(const [i,w] of drafts.entries()){
   const box=el('fieldset');box.append(el('legend','Planned window '+(i+1)));
   const id=input(48,'Opaque window ID'),since=input(40,'ISO start with offset'),until=input(40,'ISO end with offset'),ids=area(1024,'One exact execution ID per line'),
    purpose=select(PURPOSES.map(k=>[k,words(k)]),w.purpose),actor=select(ACTORS.map(k=>[k,words(k)]),w.expected_actor),
    note=area(1000,'Why these exact examples'),discover=button('Find navigation candidates in window '+(i+1)),candidateHost=el('div'),
    earlier=button('Move window '+(i+1)+' earlier'),later=button('Move window '+(i+1)+' later'),remove=button('Remove planned window '+(i+1));
   id.value=w.window_id;since.value=w.since;until.value=w.until;ids.value=w.execution_ids;note.value=w.selection_note;
   earlier.dataset.disabled=String(i===0);later.dataset.disabled=String(i===drafts.length-1);remove.dataset.disabled=String(drafts.length===1);
   for(const [n,k] of [[id,'window_id'],[since,'since'],[until,'until'],[ids,'execution_ids'],[note,'selection_note']]){
    n.oninput=()=>{w[k]=n.value;if(k==='since'||k==='until')candidateHost.replaceChildren();changed();};
   }
   purpose.onchange=()=>{w.purpose=purpose.value;changed();};actor.onchange=()=>{w.expected_actor=actor.value;changed();};
   const move=delta=>{if(!ready()||i+delta<0||i+delta>=drafts.length)return;[drafts[i],drafts[i+delta]]=[drafts[i+delta],drafts[i]];changed();drawWindows();refresh();};
   earlier.onclick=()=>move(-1);later.onclick=()=>move(1);remove.onclick=()=>{if(!ready()||drafts.length===1)return;drafts.splice(i,1);changed();drawWindows();refresh();};
   discover.onclick=async()=>{
    if(!ready())return;let dates;try{dates=normalizeWindow(w.since,w.until);}catch(e){msg.textContent=e.message;return;}
    const ticket=epoch;busy=true;lock(true);candidateHost.replaceChildren();refresh();
    try{
     const raw=await boundedRead('/v1/workflow-evidence/families',{...dates,source_event_limit:'25000',min_runs:'1',limit:'20'},readOptions);
     const v=inspectCandidates(raw,dates);
     if(!alive()||epoch!==ticket||!drafts.includes(w))return;
     candidateHost.append(el('p',v.families_returned+' of '+v.families_total+' candidate families; '+v.rows.length+' distinct displayed execution references. '+(v.source_limit_reached?'Source limit reached. ':'')+'Navigation only, not verified tasks.'));
     for(const r of v.rows){
      const pick=button('Add '+r.execution_id+' to window '+(i+1));
      pick.onclick=()=>{
       if(!ready())return;
       const current=ids.value.trim()?ids.value.trim().split(/[\s,]+/).filter(Boolean):[];
       try{const next=parseExecutionIds([...current,r.execution_id].join('\n'));ids.value=next.join('\n');w.execution_ids=ids.value;changed();}
       catch(e){msg.textContent=e.message;}
      };
      const line=el('p',r.actor_kind+' · '+(r.started_at??'Unknown start')+' · '+r.family_key+' ');line.append(pick);candidateHost.append(line);
     }
     msg.textContent='Navigation candidates loaded. Select exact examples yourself.';
    }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Candidate read failed.';}
    finally{busy=false;lock(false);refresh();}
   };
   box.append(field('Window '+(i+1)+' opaque ID',id),field('Window '+(i+1)+' start (ISO 8601)',since),field('Window '+(i+1)+' end (ISO 8601)',until),
    field('Window '+(i+1)+' declared example purpose',purpose),field('Window '+(i+1)+' expected reported actor',actor),
    discover,candidateHost,field('Window '+(i+1)+' exact execution IDs',ids),field('Window '+(i+1)+' selection note',note),earlier,later,remove);
   windowsHost.append(box);
  }
 }
 scope.oninput=rationale.oninput=changed;
 add.onclick=()=>{if(!ready()||drafts.length>=8)return;drafts.push(blank());changed();drawWindows();refresh();};
 freezeConsent.onchange=planConsent.onchange=readAllConsent.onchange=inspectConsent.onchange=prepareConsent.onchange=applyConsent.onchange=resetConsent.onchange=authorConsent.onchange=freshConsent.onchange=checkpointConsent.onchange=restoreConsent.onchange=refresh;
 checkpointFile.onchange=checkpointPin.oninput=()=>{restoreConsent.checked=false;refresh();};
 authorRepresentation.onchange=authorNotes.onchange=()=>{invalidateAuthoring();refresh();};
 resetPlan.onclick=()=>{
  if(resetPlan.disabled)return;invalidatePlan();resetConsent.checked=false;drawWindows();
  msg.textContent='Previous private collection reads cleared. Edit and freeze a new plan; existing ordinary editor evidence was not changed.';refresh();
 };
 planFile.onchange=planPin.oninput=()=>{planConsent.checked=false;refresh();};
 for(const n of [omissionConsent,actorConsent,repeatConsent,budget])n.onchange=()=>{invalidateSelection();refresh();};
 omission.oninput=()=>{invalidateSelection();refresh();};
 async function request(op,payload){
  need(bytes(JSON.stringify(payload))<=MAX_REQUEST,'Collection request exceeds local 8 MiB encoded budget; narrow selected source responses.');
  return inspectResponse(await post('/v1/ai-opportunity-handoff/evidence-collection-'+op,payload),op);
 }
 function installPlan(x){
  plan=x;resetConsent.checked=false;const v=x.value;scope.value=v.scope_label;rationale.value=v.selection_note;
  drafts=v.windows.map(w=>({...w,execution_ids:w.execution_ids.join('\n')}));counter=Math.max(counter,drafts.length);
  reads=readTemplate(v);drawWindows();drawReadRows();
  planHost.replaceChildren(el('p',v.window_count+' planned windows · '+v.requested_execution_occurrence_count+' requested execution occurrences · '+v.distinct_requested_execution_id_count+' distinct reported execution IDs.'),
   el('p','Plan SHA-256: '+v.plan_sha256),details('Inspect declared overlapping windows and repeated requested IDs',pre(v.requested_overlaps)));
 }
 freeze.onclick=async()=>{
  if(freeze.disabled)return;const s=spec(),ticket=++epoch;busy=true;lock(true);invalidateReport();refresh();
  try{
   const x=await request('freeze',{spec:s,confirmed:true});inspectPlan(x.value,s);
   if(!alive()||epoch!==ticket||!freezeConsent.checked)return;
   installPlan(x);msg.textContent='Exact collection plan frozen. Retain its digest independently; no read has occurred.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Collection plan refused.';}
  finally{busy=false;freezeConsent.checked=false;lock(false);refresh();}
 };
 savePlan.onclick=()=>{if(!savePlan.disabled)save('owg-frozen-evidence-collection-plan.json',plan);};
 restorePlan.onclick=async()=>{
  if(restorePlan.disabled)return;const f=planFile.files[0],h=planPin.value.trim(),ticket=++epoch;busy=true;lock(true);refresh();
  try{
   const raw=await fileText(f,MAX_REPORT),v=JSON.parse(raw);
   need(v.plan_sha256===h&&v.format===formats.freeze[0],'Wrong original retained collection plan.');
   const s=normalizeSpec({scope_label:v.scope_label,selection_note:v.selection_note,windows:v.windows});
   const x=await request('freeze',{spec:s,confirmed:true});inspectPlan(x.value,s);
   need(x.value.plan_sha256===h&&equal(x.value,v),'Frozen collection plan differs.');
   if(!alive()||epoch!==ticket||!planConsent.checked||planFile.files[0]!==f||planPin.value.trim()!==h)return;
   invalidateReport();installPlan(x);msg.textContent='Exact collection plan restored. Every original read must be retrieved again or imported explicitly.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Plan restore refused.';}
  finally{busy=false;planConsent.checked=false;lock(false);refresh();}
 };
 function drawReadRows(){
  readHost.replaceChildren();if(!plan)return;
  for(const [i,w] of plan.value.windows.entries()){
   const d=reads[i],box=el('fieldset'),load=button('Retrieve '+w.window_id),saveSource=button('Download original '+w.window_id+' response'),
    importSource=file(),importButton=button('Use retained original '+w.window_id+' response'),clear=button('Clear retained '+w.window_id+' response');
   box.append(el('legend',w.window_id+' · '+words(w.purpose)),el('p',w.since+' → '+w.until+' · '+w.execution_ids.length+' requested execution IDs.'),
    el('p','Read state: '+words(d.state)+(d.failure_note?' · '+d.failure_note:'')));
   if(d.state==='retrieved'){
    try{const x=inspectOriginal(d.source_json,w);box.append(el('p',x.rows.length+' execution occurrences · '+x.events+' event occurrences · '+x.rawBytes+' original bytes.'));}
    catch{box.append(el('p','Retained original response cannot be inspected. Retrieve again.'));}
   }
   load.dataset.disabled=String(d.state==='retrieved');saveSource.dataset.disabled=String(d.state!=='retrieved');clear.dataset.disabled=String(d.state==='not_attempted');
   load.onclick=()=>collect([i]);
   saveSource.onclick=()=>{if(ready()&&reads[i].state==='retrieved')download('owg-original-'+w.window_id+'.json','application/json',reads[i].source_json);};
   clear.onclick=()=>{if(!ready())return;reads[i]=readTemplate(plan.value)[i];epoch++;invalidateReport();drawReadRows();refresh();};
   importSource.dataset.disabled=String(d.state==='retrieved');importButton.dataset.disabled='true';importSource.onchange=()=>{importButton.dataset.disabled=String(d.state==='retrieved'||!importSource.files?.[0]);refresh();};
   importButton.onclick=async()=>{
    if(!ready()||reads[i].state==='retrieved'||!importSource.files?.[0])return;const f=importSource.files[0],p=plan,ticket=++epoch;busy=true;lock(true);refresh();
    try{
     const raw=await fileText(f);inspectOriginal(raw,w);
     if(!alive()||epoch!==ticket||plan!==p)return;
     const aggregate=reads.reduce((n,r,j)=>n+(j!==i&&r.state==='retrieved'?bytes(r.source_json):0),bytes(raw));
     need(aggregate<=MAX_REQUEST,'Retained originals exceed 8 MiB aggregate budget.');
     reads[i]={window_id:w.window_id,state:'retrieved',source_json:raw,failure_note:null};invalidateReport();drawReadRows();
     msg.textContent='Retained original response matched exact frozen selection. Its source authenticity was not independently verified.';
    }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Retained source refused.';}
    finally{busy=false;lock(false);refresh();}
   };
   box.append(load,saveSource,clear,field('Retained original '+w.window_id+' JSON',importSource),importButton);readHost.append(box);
  }
 }
 async function collect(indexes){
  if(!ready()||!plan)return;
  const p=plan,ticket=++epoch;busy=true;controller=new AbortController();lock(true);invalidateReport();refresh();
  try{
   for(const i of indexes){
    if(controller.signal.aborted||!alive()||epoch!==ticket||plan!==p)break;
    if(reads[i].state==='retrieved')continue;
    const w=p.value.windows[i];msg.textContent='Retrieving exact '+w.window_id+' from the local evidence store.';
    const result=await retrieveWindow(w,{...readOptions,signal:controller.signal});
    if(!alive()||epoch!==ticket||plan!==p)break;
    if(result.state==='retrieved'){
     const aggregate=reads.reduce((n,r,j)=>n+(j!==i&&r.state==='retrieved'?bytes(r.source_json):0),bytes(result.source_json));
     if(aggregate>MAX_REQUEST){reads[i]={window_id:w.window_id,state:'response_too_large',source_json:null,failure_note:'Aggregate retained original evidence exceeds 8 MiB.'};}
     else reads[i]=result;
    }else reads[i]=result;
    drawReadRows();refresh();
   }
   if(alive()&&epoch===ticket)msg.textContent=controller.signal.aborted?'Collection cancelled. Retained successful reads and all untouched planned dispositions remain visible.':'Requested reads completed. Inspect all frozen dispositions before selecting a packet.';
  }finally{controller=null;busy=false;readAllConsent.checked=false;lock(false);refresh();}
 }
 readAll.onclick=()=>{if(!readAll.disabled)collect(reads.map((r,i)=>r.state==='retrieved'?-1:i).filter(i=>i>=0));};
 cancel.onclick=()=>{if(!cancel.disabled)controller?.abort();};
 const readPayload=()=>({plan_json:plan.raw,expected_plan_sha256:plan.value.plan_sha256,reads:reads.map(r=>({...r})),confirmed:true});
 function drawReport(v){
  const c=v.counts;
  reportHost.replaceChildren(el('p','Inspection SHA-256: '+v.report_sha256),
   el('p',c.retained_execution_occurrence_count+' retained execution occurrences of '+c.requested_execution_occurrence_count+' requested; '+c.retained_event_occurrence_count+' retained event occurrences.'),
   table(['Window','Read state','Events','Reported actor mismatch','Coverage flags'],v.window_rows.map(r=>[r.window_id,words(r.state),
    r.retained_source?.selected_event_occurrence_count??'Not retained',r.retained_source?.actor_mismatch_occurrence_count??'Unknown',
    r.retained_source?Object.values(r.retained_source.coverage_gap_counts).reduce((a,b)=>a+b,0):'Unknown'])),
   el('p','Distinct reported references do not establish unique work, cross-actor handoffs or representative company coverage.'),
   details('Inspect retained coverage, repeated references and source digest inventory',pre(v.overlap)));
  selectionHost.replaceChildren();
  for(const r of v.window_rows){
   const cb=check();cb.checked=selected.has(r.window_id);cb.dataset.disabled=String(r.state!=='retrieved');
   cb.onchange=()=>{if(cb.checked)selected.add(r.window_id);else selected.delete(r.window_id);omissionConsent.checked=actorConsent.checked=repeatConsent.checked=false;invalidateSelection();refresh();};
   selectionHost.append(field('Include '+r.window_id+' ('+words(r.state)+') in ordinary packet',cb));
  }
 }
 inspect.onclick=async()=>{
  if(inspect.disabled)return;const p=plan,ticket=++epoch,payload=readPayload();busy=true;lock(true);refresh();
  try{
   const x=await request('inspect',payload);inspectReport(x.value,p.value,payload.reads);
   if(!alive()||epoch!==ticket||plan!==p||!inspectConsent.checked)return;
   invalidateReport();report=x;selected=new Set(x.value.window_rows.filter(r=>r.state==='retrieved').map(r=>r.window_id));drawReport(x.value);
   msg.textContent='All planned read dispositions inspected. Review missing windows, reported actor mismatches, and repeated references before selecting evidence.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Collection inspection refused.';}
  finally{busy=false;inspectConsent.checked=false;lock(false);refresh();}
 };
 saveReport.onclick=()=>{if(!saveReport.disabled)save('owg-private-evidence-collection-inspection.json',report);};
 function selectionSpec(){
  return {included_window_ids:plan.value.windows.filter(w=>selected.has(w.window_id)).map(w=>w.window_id),omission_note:omission.value,
   confirm_omissions_reviewed:omissionConsent.checked,confirm_actor_mismatches_reviewed:actorConsent.checked,
   confirm_repeated_references_reviewed:repeatConsent.checked,max_packet_bytes:Number(budget.value)};
 }
 prepare.onclick=async()=>{
  if(prepare.disabled)return;const p=plan,r=report,s=selectionSpec(),ticket=++epoch;busy=true;lock(true);refresh();
  try{
   const x=await request('prepare',{...readPayload(),expected_report_sha256:r.value.report_sha256,selection:s});
   inspectSelection(x.value,x.packet,p.value,r.value,s);
   if(!alive()||epoch!==ticket||plan!==p||report!==r||!prepareConsent.checked||!equal(s,selectionSpec()))return;
   invalidateAuthoring();invalidateCheckpointConsent();receipt={...x,spec:s};drawReceipt(receipt);
   msg.textContent='Ordinary evidence packet prepared locally. Explicitly select it for the proposal editor.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Packet preparation refused; existing proposal inputs remain unchanged.';}
  finally{busy=false;prepareConsent.checked=false;lock(false);refresh();}
 };
 function drawReceipt(x){
  selectionOutput.replaceChildren(el('p','Selected packet SHA-256: '+x.value.packet_sha256+' · receipt '+x.value.selection_sha256),
    el('p',x.packet.event_count+' selected event occurrences; '+x.packet.coverage_gap_count+' coverage gaps; '+x.packet.packet_bytes+' packet bytes.'),
    el('p',x.value.excluded_window_rows.length+' planned windows excluded. No selected canonical event silently dropped.'));
 }
 saveReceipt.onclick=()=>{if(!saveReceipt.disabled)save('owg-selected-evidence-collection-receipt.json',receipt);};
 author.onclick=async()=>{
  if(author.disabled)return;
  const p=plan,r=report,selectedReceipt=receipt,s=receipt.spec,ticket=++epoch,
   options={representation:authorRepresentation.value,include_declared_notes:authorNotes.checked};
  busy=true;lock(true);authored=null;authorHost.replaceChildren();refresh();
  try{
   const x=await request('author',{...readPayload(),expected_report_sha256:r.value.report_sha256,selection:s,
    expected_selection_sha256:selectedReceipt.value.selection_sha256,authoring_options:options});
   inspectAuthoring(x.value,p.value,r.value,selectedReceipt.value,selectedReceipt.packet,options);
   if(!alive()||epoch!==ticket||plan!==p||report!==r||receipt!==selectedReceipt||!authorConsent.checked||
    authorRepresentation.value!==options.representation||authorNotes.checked!==options.include_declared_notes)return;
   authored=x;const c=x.value.collection_context;
   authorHost.replaceChildren(el('p','Collection-aware authoring SHA-256: '+x.value.authoring_sha256),
    el('p',c.selected_window_count+' selected windows of '+c.planned_window_count+' planned; '+c.omitted_scope_summary.omitted_unretained_window_count+' unretained omitted.'),
    el('p','Private plan, raw failure notes and excluded source payloads are not attached. Selected evidence and any explicitly included notes may contain sensitive data.'),
    details('Inspect exact collection context supplied to AI',pre(c)));
   msg.textContent='Collection-aware external authoring handoff prepared locally. No upload or inference occurred.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Collection authoring preparation refused.';}
  finally{busy=false;authorConsent.checked=false;lock(false);refresh();}
 };
 saveAuthor.onclick=()=>{if(!saveAuthor.disabled)save('owg-collection-aware-authoring-handoff.json',authored);};
 saveContext.onclick=()=>{if(!saveContext.disabled)download('owg-selected-collection-context.json','application/json',JSON.stringify(authored.value.collection_context,null,2)+'\n');};
 function selectedPayload(){
  const ids=receipt.value.included_window_ids,m=by(reads,'window_id'),originals=ids.map(k=>({window_id:k,raw:m.get(k).source_json}));
  return {originals,packet:receipt.packet,receipt:receipt.value};
 }
 applyFresh.onclick=()=>{
  if(applyFresh.disabled)return;
  try{
   onApplyFresh(selectedPayload());freshConsent.checked=false;
   msg.textContent='Selected collection installed as fresh revision evidence. The ordinary original proposal and packet remain unchanged. Review scope limitations separately.';
  }catch(e){msg.textContent=e.message||'Fresh revision selection refused.';}refresh();
 };
 apply.onclick=()=>{
  if(apply.disabled)return;
  try{
   onApply(selectedPayload());applyConsent.checked=false;
   msg.textContent='Exact selected original files and packet installed in ordinary proposal editor. Previous proposal review was cleared.';
  }catch(e){msg.textContent=e.message||'Editor replacement refused.';}refresh();
 };
 function checkpointInputs(){
  return {plan_json:plan.raw,plan_sha256:plan.value.plan_sha256,reads:reads.map(r=>({...r})),
   report_sha256:report?.value.report_sha256??null,
   selection:receipt?{spec:receipt.spec,selection_sha256:receipt.value.selection_sha256,packet_sha256:receipt.packet.packet_sha256}:null};
 }
 saveCheckpoint.onclick=async()=>{
  if(saveCheckpoint.disabled)return;const ticket=epoch,p=plan,x=checkpointInputs();busy=true;lock(true);refresh();
  try{
   const req=checkpointModule.checkpointRequest(x,checkpointCore);
   const v=checkpointModule.inspectCreated(await post('/v1/ai-opportunity-handoff/evidence-collection-checkpoint',req),x,checkpointCore);
   if(!alive()||epoch!==ticket||plan!==p||!checkpointConsent.checked)return;
   save('owg-PRIVATE-collection-checkpoint.json',v);
   msg.textContent='Private collection checkpoint SHA-256: '+v.value.checkpoint_sha256+'. Retain independently and locally; do not send this file to external AI.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Private collection checkpoint refused.';}
  finally{busy=false;checkpointConsent.checked=false;lock(false);refresh();}
 };
 restoreCheckpoint.onclick=async()=>{
  if(restoreCheckpoint.disabled)return;
  const f=checkpointFile.files[0],h=checkpointPin.value.trim(),ticket=++epoch;busy=true;lock(true);refresh();
  try{
   const {raw,payload}=await checkpointModule.restoreRequest(f,h,checkpointCore);
   const v=checkpointModule.inspectRestored(await post('/v1/ai-opportunity-handoff/evidence-collection-restore',payload),raw,h,checkpointCore);
   if(!alive()||epoch!==ticket||!restoreConsent.checked||checkpointFile.files[0]!==f||checkpointPin.value.trim()!==h)return;
   // All original bytes and stage digests replayed before replacing private
   // draft state. The ordinary editor is not touched. No checkbox restored.
   invalidateReport();installPlan(v.plan);
   const byWindow=by(v.reads,'window_id');reads=plan.value.windows.map(w=>byWindow.get(w.window_id));drawReadRows();
   if(v.report){
    report=v.report;selected=new Set(v.receipt?v.receipt.value.included_window_ids:v.report.value.window_rows.filter(r=>r.state==='retrieved').map(r=>r.window_id));
    drawReport(v.report.value);
   }
   if(v.receipt){
    receipt=v.receipt;omission.value=receipt.spec.omission_note;budget.value=String(receipt.spec.max_packet_bytes);drawReceipt(receipt);
   }
   freezeConsent.checked=resetConsent.checked=planConsent.checked=readAllConsent.checked=inspectConsent.checked=
    omissionConsent.checked=actorConsent.checked=repeatConsent.checked=prepareConsent.checked=authorConsent.checked=
    applyConsent.checked=freshConsent.checked=checkpointConsent.checked=false;
   checkpointFile.value='';checkpointPin.value='';
   msg.textContent='Exact private collection checkpoint restored. No ordinary editor selection, live read, sharing or final confirmation restored.';
  }catch(e){if(alive()&&epoch===ticket)msg.textContent=e.message||'Private collection checkpoint restore refused; existing collection remains unchanged.';}
  finally{busy=false;restoreConsent.checked=false;lock(false);refresh();}
 };
 drafts.push(blank());drawWindows();
 root.append(el('p','Freeze explicit work periods and examples before retrieving them. Review all failures, gaps and overlap. The original source responses stay separate; no inferred workflow or representative company sample is asserted.'),
  field('Collection scope label',scope),field('Declared collection selection rationale',rationale),windowsHost,add,
  field('I explicitly freeze this selected work sample before retrieval.',freezeConsent),freeze,savePlan,planHost,
  field('Original frozen collection plan JSON',planFile),field('Independent collection plan SHA-256',planPin),
  field('I explicitly restore this exact plan without retained reads.',planConsent),restorePlan,
  field('I retained any needed original files and explicitly discard the current collection reads to edit the plan.',resetConsent),resetPlan,readHost,
  field('I explicitly retrieve the outstanding frozen windows locally.',readAllConsent),readAll,cancel,
  field('I explicitly inspect all planned read dispositions and retained sources.',inspectConsent),inspect,reportHost,saveReport,selectionHost,
  field('Explain every excluded or unsuccessful planned window',omission),
  field('I reviewed the omitted or unsuccessful planned windows and their limitations.',omissionConsent),
  field('I reviewed the selected reported actor mismatches.',actorConsent),
  field('I reviewed repeated selected execution and event references; no deduplication is implied.',repeatConsent),
  field('Selected ordinary packet byte budget',budget),field('I explicitly prepare the ordinary packet from this exact selected collection.',prepareConsent),prepare,selectionOutput,saveReceipt,
  el('h4','Supply scope limitations to your external AI'),el('p','The external handoff includes selected evidence and an aggregate omitted-window context. The private collection plan and report are not attached.'),
  field('Collection authoring evidence representation',authorRepresentation),
  field('Include declared collection scope, rationale and omission notes (optional; may contain private information)',authorNotes),
  field('I explicitly prepare this exact collection-aware external authoring handoff; sharing is separate.',authorConsent),author,authorHost,saveAuthor,saveContext,
  field('I explicitly replace the ordinary evidence and proposal inputs with this selected packet; no approval transfers.',applyConsent),apply,
  el('p','Alternatively, keep a structurally reviewed original proposal and use this different packet as fresh revision evidence. Export the collection context separately with fresh revision feedback when appropriate.'),
  field('I explicitly replace only the fresh revision evidence selection, not the reviewed original proposal or its evidence.',freshConsent),applyFresh,
  el('h4','Pause or resume private collection work'),
  el('p','The private checkpoint retains every original read, failure declaration and any exact inspected/selected stage. Keep it locally, not in external AI.'),
  field('I explicitly retain a private collection checkpoint.',checkpointConsent),saveCheckpoint,
  field('Private collection checkpoint JSON',checkpointFile),field('Independent collection checkpoint SHA-256',checkpointPin),
  field('I explicitly replace the current private collection with this exact checkpoint, without changing ordinary editor inputs.',restoreConsent),restoreCheckpoint,msg);
 host.append(root);refresh();return {refresh,clear(){disposed=true;epoch++;controller?.abort();reads=[];drafts=[];root.replaceChildren();}};
}
