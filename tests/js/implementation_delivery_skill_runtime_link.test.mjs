import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as D from '../../dashboard/implementation_delivery_skill_shadow_decision.js';
import * as P from '../../dashboard/implementation_delivery_skill_portfolio.js';
import * as R from '../../dashboard/implementation_delivery_skill_release_review.js';
import * as T from '../../dashboard/implementation_delivery_skill_target_inspection.js';
import * as F from '../../dashboard/implementation_delivery_skill_target_fleet.js';
import * as L from '../../dashboard/implementation_delivery_skill_runtime_link.js';
import {portfolioFixtures} from './fixtures/implementation_delivery_skill_portfolio.mjs';
import {releaseFixtures} from './fixtures/implementation_delivery_skill_release_review.mjs';
import {targetFixtures} from './fixtures/implementation_delivery_skill_target_inspection.mjs';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function runtimeLinkCases({S,D,P,R,T,F,L,portfolioFixtures,releaseFixtures,targetFixtures,assert}){
  const f=targetFixtures({S,D,P,R,T,portfolioFixtures,releaseFixtures});
  const {p,repin,scenario,basis,request,capture}=f;
  const depA='dep_'+'1'.repeat(16),depB='dep_'+'2'.repeat(16);
  const utc=m=>new Date(m*60000).toISOString();
  async function setup(){
    const g=await scenario(),a=await request(g.b),b=await request(g.b,{target_id:'target_b',target_binding_sha256:p('e')});
    const fleet=await F.makeTargetFleetScope(g.b,{coordinator_id:'fleet_coordinator',inventory_review_sha256:p('f'),
      declared_frozen_minute:140,requests:[a,b].map(request=>({request,request_sha256:request.request_sha256})),exclusions:[]},true);
    let history=await F.makeTargetFleetHistory(g.b,fleet,fleet.fleet_scope_sha256,[],true);
    const checkpoint=await T.makeTargetCheckpoint(a,a.request_sha256,[await capture(a)],true);
    history=await F.appendTargetFleetReturn(g.b,fleet,fleet.fleet_scope_sha256,history,history.fleet_history_sha256,
      {checkpoint,checkpoint_sha256:checkpoint.checkpoint_sha256,declared_received_minute:143,supersedes_checkpoint_sha256:null},true);
    const current=await basis(g.g,g.x.h,155),report=await F.makeTargetFleetReport(current,fleet,fleet.fleet_scope_sha256,history,history.fleet_history_sha256,true);
    return {...g,a,bRequest:b,fleet,history,current,report};
  }
  function spec(g,changes={}){
    return {reviewer_id:'runtime_reviewer',review_record_sha256:p('f'),declared_review_minute:155,window_from_minute:140,window_before_minute:155,
      selections:[{request_sha256:g.a.request_sha256,deployment_id:depA,expected_reported_spec_sha256:p('a'),mapping_review_sha256:p('1'),unmapped_reason:null},
        {request_sha256:g.bRequest.request_sha256,deployment_id:depB,expected_reported_spec_sha256:p('b'),mapping_review_sha256:p('2'),unmapped_reason:null}],...changes};
  }
  async function mapping(g,changes={}){return L.makeRuntimeMapping(g.current,g.fleet,g.fleet.fleet_scope_sha256,spec(g,changes),true);}
  const rows=(n,dep=depA,expected=p('a'))=>Array.from({length:n},(_,i)=>{
    const id='run_'+String(i).padStart(4,'0'),h=(i+1).toString(16).padStart(64,'0');
    // Equal timestamps intentionally exercise the server's run-ID tie order.
    return {reference:{deployment_id:dep,run_id:id,run_sha256:h},run_id:id,started_at:utc(151),finished_at:L.RUN_STATES[i%L.RUN_STATES.length]==='running'?null:utc(152),
      status:L.RUN_STATES[i%L.RUN_STATES.length],reported_spec_sha256:i%3===0?expected:i%3===1?p('c'):null,
      attribution:i%3===0?'attached_design':i%3===1?'declared_other':'unknown',
      outcome_reported_verified:i%3===0?true:i%3===1?false:null,step_count:i%5,first_reported_issue:null};
  });
  function reader(m,all,dep=depA,attached=p('a'),mutate=(p)=>p){
    const calls=[];
    const read=async(id,filters)=>{
      calls.push({id,filters});assert.equal(id,dep);
      assert.equal(filters.limit,L.PAGE_SIZE);
      assert(S.equal(Object.fromEntries(Object.keys(L.runtimeFilters(m)).map(k=>[k,filters[k]])),L.runtimeFilters(m)));
      assert.equal(filters.expected_population_sha256,filters.offset===0?null:p('d'));
      const status_counts=Object.fromEntries(L.RUN_STATES.map(k=>[k,all.filter(r=>r.status===k).length]));
      const page={format:'openworkgraph.retained-run-evidence.v1',deployment_id:dep,deployment_name:'Private deployment name',
        attached_design_sha256:attached,population_sha256:p('d'),filters:L.runtimeFilters(m),matching_runs:all.length,
        matching_steps:all.reduce((n,r)=>n+r.step_count,0),status_counts,rows:all.slice(filters.offset,filters.offset+filters.limit),
        offset:filters.offset,next_offset:filters.offset+filters.limit<all.length?filters.offset+filters.limit:null,
        reported_by_the_automation_not_verified_by_owg:true,execution_authorized:false,causal_claims:false,business_outcomes_verified:false,
        source_state_verified:false,runtime_contacted:false};
      return mutate(page,filters);
    };
    return {read,calls};
  }
  async function collect(m,requestPin,all,mutate){return L.collectRuntimeSnapshot(m,m.mapping_sha256,requestPin,reader(m,all,depA,p('a'),mutate).read,true);}
  async function coverage(g,m,snapshots){
    return L.makeRuntimeCoverage(g.current,g.fleet,g.fleet.fleet_scope_sha256,g.history,g.history.fleet_history_sha256,g.report,g.report.report_sha256,
      m,m.mapping_sha256,snapshots.map(snapshot=>({snapshot,snapshot_sha256:snapshot.snapshot_sha256})),true);
  }
  return [
    ['complete mapping retains all targets and original exact release lineage',async()=>{
      const g=await setup(),m=await mapping(g);
      assert.equal(m.selected_target_assignment_count,2);assert.equal(m.mapped_target_assignment_count,2);
      assert.equal(m.rows.find(r=>r.request_sha256===g.a.request_sha256).decision_sha256,g.a.decision_sha256);
      assert.equal(m.window_basis,'reported_run_start_half_open_utc');assert.equal(m.actual_runtime_identity_verified,false);
      await L.inspectRuntimeMapping(m,m.mapping_sha256);
      await L.verifyRuntimeMapping(g.current,g.fleet,g.fleet.fleet_scope_sha256,m,m.mapping_sha256);
    }],
    ['explicit unmapped declarations are not zero-run observations',async()=>{
      const g=await setup(),v=spec(g),m=await mapping(g,{selections:[v.selections[0],{...v.selections[1],deployment_id:null,
        expected_reported_spec_sha256:null,unmapped_reason:'shared_runtime_cannot_disaggregate'}]});
      const report=await coverage(g,m,[]);
      assert.equal(report.coverage_counts.not_mapped,1);assert.equal(report.coverage_counts.mapped_not_collected,1);
      assert(report.rows.every(r=>r.retained_run_count===null));assert.equal(report.known_retained_run_count,0);
      assert.equal(report.uncollected_run_population_unknown,true);
    }],
    ['mapping forbids duplicate deployment attribution, missing targets and invalid windows',async()=>{
      const g=await setup(),v=spec(g);
      for(const changes of [{selections:v.selections.slice(0,1)},{selections:[v.selections[0],{...v.selections[1],deployment_id:depA}]},
        {window_from_minute:139},{window_before_minute:140},{declared_review_minute:156},
        {selections:[v.selections[0],{...v.selections[1],deployment_id:null,expected_reported_spec_sha256:null}]}]){
        await assert.rejects(()=>mapping(g,changes));
      }
    }],
    ['resealed mapping may not alter original target package or request',async()=>{
      const g=await setup(),m=await mapping(g),changed=await repin(m,'mapping_sha256',{rows:m.rows.map((r,i)=>i===0?{...r,desired_skill_sha256:p('0')}:r)});
      await L.inspectRuntimeMapping(changed,changed.mapping_sha256);
      await assert.rejects(()=>L.verifyRuntimeMapping(g.current,g.fleet,g.fleet.fleet_scope_sha256,changed,changed.mapping_sha256));
    }],
    ['complete pinned paging reconciles statuses, attribution, step and outcome denominators',async()=>{
      const g=await setup(),m=await mapping(g),all=rows(205),source=reader(m,all);
      const s=await L.collectRuntimeSnapshot(m,m.mapping_sha256,g.a.request_sha256,source.read,true);
      assert.equal(source.calls.length,3);assert.equal(s.page_count,3);assert.equal(s.retained_run_count,205);
      assert.equal(s.reported_spec_counts.declared_expected_spec,69);assert.equal(s.reported_spec_counts.declared_other_spec,68);
      assert.equal(s.reported_spec_counts.unknown_spec,68);assert.equal(s.status_counts.succeeded,41);
      assert.equal(s.outcome_flag_counts.reported_true,69);assert.equal(s.outcome_flag_counts.reported_false,68);
      assert.equal(s.outcome_flag_counts.not_reported,68);assert.equal(s.retained_step_count,410);
      assert.equal(s.runs_starting_at_or_after_original_declared_expiry,205);
      assert(!S.canonical(s).includes('Private deployment name'));assert.equal(s.business_outcome_verified,false);
      await L.inspectRuntimeSnapshot(m,m.mapping_sha256,s,s.snapshot_sha256);
    }],
    ['zero complete retained runs remains distinct from missing snapshot',async()=>{
      const g=await setup(),m=await mapping(g),s=await collect(m,g.a.request_sha256,[]),r=await coverage(g,m,[s]);
      assert.equal(s.page_count,1);assert.equal(s.retained_run_count,0);
      assert.equal(r.coverage_counts.collected_empty,1);assert.equal(r.coverage_counts.mapped_not_collected,1);
      assert.equal(r.rows.find(x=>x.target_id==='target_a').retained_run_count,0);
      assert.equal(r.rows.find(x=>x.target_id==='target_b').retained_run_count,null);
    }],
    ['changed population pin, metadata, filters or offset refuses entire collection',async()=>{
      const g=await setup(),m=await mapping(g),all=rows(101);
      for(const modify of [p=>p.offset?{...p,population_sha256:'0'.repeat(64)}:p,
        p=>p.offset?{...p,matching_steps:p.matching_steps+1}:p,
        p=>({...p,filters:{...p.filters,status:'succeeded'}}),p=>({...p,offset:1}),
        p=>({...p,next_offset:null}),p=>({...p,rows:p.rows.slice(1)})]){
        await assert.rejects(()=>collect(m,g.a.request_sha256,all,modify));
      }
    }],
    ['inconsistent row totals, duplicate runs, wrong deployment and ordering fail closed',async()=>{
      const g=await setup(),m=await mapping(g),all=rows(3);
      for(const modify of [p=>({...p,matching_steps:p.matching_steps+1}),
        p=>({...p,status_counts:{...p.status_counts,succeeded:0,failed:2}}),
        p=>({...p,rows:[p.rows[0],p.rows[0],p.rows[2]]}),
        p=>({...p,rows:p.rows.slice().reverse()}),
        p=>({...p,rows:p.rows.map(r=>({...r,reference:{...r.reference,deployment_id:depB}}))}),
        p=>({...p,rows:p.rows.map(r=>({...r,attribution:'unknown'}))}),
        p=>({...p,rows:p.rows.map(r=>({...r,status:'running'}))})]){
        await assert.rejects(()=>collect(m,g.a.request_sha256,all,modify));
      }
    }],
    ['half-open time window and exact microsecond ordering preserved',async()=>{
      const g=await setup(),m=await mapping(g),a=rows(2);
      a[0]={...a[0],started_at:'1970-01-01T02:31:00.000002Z'};
      a[1]={...a[1],started_at:'1970-01-01T02:31:00.000001Z'};
      const s=await collect(m,g.a.request_sha256,a);assert.equal(s.retained_run_count,2);
      assert(L.timestampKey(a[0].started_at)>L.timestampKey(a[1].started_at));
      await assert.rejects(()=>collect(m,g.a.request_sha256,a.slice().reverse()));
      await assert.rejects(()=>collect(m,g.a.request_sha256,[{...a[0],started_at:utc(155),finished_at:utc(155)}]));
      await assert.rejects(()=>collect(m,g.a.request_sha256,[{...a[0],started_at:utc(139)}]));
    }],
    ['retained run at original declared expiry is counted without claiming unauthorized execution',async()=>{
      const g=await setup(),m=await mapping(g),a=rows(2);
      a[0]={...a[0],started_at:utc(150)};a[1]={...a[1],started_at:'1970-01-01T02:29:59.999999Z'};
      const s=await collect(m,g.a.request_sha256,a);assert.equal(s.runs_starting_at_or_after_original_declared_expiry,1);
      assert.equal(s.execution_authorized,false);assert.equal(s.actual_chronology_verified,false);
    }],
    ['over-budget source fails instead of returning partial evidence',async()=>{
      const g=await setup(),m=await mapping(g);
      await assert.rejects(()=>collect(m,g.a.request_sha256,rows(L.MAX_RUNS+1)));
    }],
    ['no attached design retains separately reviewed expected-spec comparison',async()=>{
      const g=await setup(),m=await mapping(g),all=rows(3).map(r=>({...r,attribution:r.reported_spec_sha256===null?'unknown':'no_attached_design'}));
      const s=await L.collectRuntimeSnapshot(m,m.mapping_sha256,g.a.request_sha256,reader(m,all,depA,null).read,true);
      assert.equal(s.attached_design_sha256,null);assert.equal(s.reported_spec_counts.declared_expected_spec,1);
      assert.equal(s.actual_reported_spec_verified,false);
    }],
    ['runtime coverage preserves expired release and selected file observation separately',async()=>{
      const g=await setup(),m=await mapping(g),s=await collect(m,g.a.request_sha256,rows(3)),r=await coverage(g,m,[s]);
      assert.equal(r.original_assignment_count,5);assert.equal(r.selected_target_assignment_count,2);assert.equal(r.known_retained_run_count,3);
      const a=r.rows.find(x=>x.target_id==='target_a');assert.equal(a.target_state,'release_record_no_longer_current');
      assert.equal(a.latest_selected_files_match,true);assert.equal(a.runtime_coverage_state,'collected_reported_runs');
      assert.equal(a.actual_executed_skill_verified,false);assert.equal(r.includes_original_run_identifiers,false);
      assert(!S.canonical(r).includes('run_0000'));
      await L.verifyRuntimeCoverage(g.current,g.fleet,g.fleet.fleet_scope_sha256,g.history,g.history.fleet_history_sha256,g.report,g.report.report_sha256,
        m,m.mapping_sha256,[{snapshot:s,snapshot_sha256:s.snapshot_sha256}],r,r.report_sha256);
    }],
    ['wrong snapshot mapping, duplicate snapshot and unsupported authority rejected',async()=>{
      const g=await setup(),m=await mapping(g),s=await collect(m,g.a.request_sha256,rows(3));
      await assert.rejects(()=>coverage(g,m,[s,s]));
      const fake=await repin(s,'snapshot_sha256',{business_outcome_verified:true});
      await assert.rejects(()=>L.inspectRuntimeSnapshot(m,m.mapping_sha256,fake,fake.snapshot_sha256));
      const changed=await mapping(g,{window_before_minute:154});
      await assert.rejects(()=>coverage(g,changed,[s]));
    }],
    ['all reads and final reconciliation require explicit confirmation',async()=>{
      const g=await setup(),m=await mapping(g),source=reader(m,[]);
      await assert.rejects(()=>L.collectRuntimeSnapshot(m,m.mapping_sha256,g.a.request_sha256,source.read,false));assert.equal(source.calls.length,0);
      await assert.rejects(()=>L.makeRuntimeMapping(g.current,g.fleet,g.fleet.fleet_scope_sha256,spec(g),false));
      await assert.rejects(()=>L.makeRuntimeCoverage(g.current,g.fleet,g.fleet.fleet_scope_sha256,g.history,g.history.fleet_history_sha256,g.report,g.report.report_sha256,
        m,m.mapping_sha256,[],false));
    }]
  ];
}
for(const [name,fn] of runtimeLinkCases({S,D,P,R,T,F,L,portfolioFixtures,releaseFixtures,targetFixtures,assert}))test(name,fn);
