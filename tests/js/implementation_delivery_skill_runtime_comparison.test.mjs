import test from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as L from '../../dashboard/implementation_delivery_skill_runtime_link.js';
import * as C from '../../dashboard/implementation_delivery_skill_runtime_comparison.js';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function comparisonCases({S,L,C,assert}){
  const p=x=>x.repeat(64),utc=m=>new Date(m*60000).toISOString(),dep='dep_'+'1'.repeat(16),depB='dep_'+'2'.repeat(16);
  const flags=Object.fromEntries(['execution_authorized','deployment_verified','production_approval_granted','actual_runtime_identity_verified',
    'actual_executed_skill_verified','actual_reported_spec_verified','business_outcome_verified','source_authenticity_verified',
    'complete_runtime_population_verified','causal_effect_verified','external_sharing_authorized','actual_chronology_verified',
    'provider_contacted','runtime_contacted','new_runtime_store_created'].map(k=>[k,false]));
  const row={project_id:'project_a',skill_name:'skill_a',target_id:'target_a',target_binding_sha256:p('1'),assignment_sha256:p('2'),
    decision_sha256:p('3'),desired_package_sha256:p('4'),desired_skill_sha256:p('5'),original_request_issued_minute:140,
    original_declared_release_valid_until_minute:160,request_sha256:p('6'),deployment_id:dep,expected_reported_spec_sha256:p('a'),
    mapping_review_sha256:p('7'),unmapped_reason:null};
  const second={...row,target_id:'target_b',target_binding_sha256:p('0'),request_sha256:p('7'),deployment_id:depB,expected_reported_spec_sha256:p('b')};
  const unmapped=x=>({...x,deployment_id:null,expected_reported_spec_sha256:null,unmapped_reason:'monitoring_access_unavailable'});
  async function mapping(from,before,rows=[row,second],changes={}){
    const mapped=rows.filter(x=>x.deployment_id!==null).length;
    return S.seal(L.MAP,{scope_sha256:p('8'),fleet_scope_sha256:p('9'),reviewer_id:'mapping_reviewer',review_record_sha256:p('f'),
      declared_review_minute:before,window_from_minute:from,window_before_minute:before,selected_target_assignment_count:rows.length,
      mapped_target_assignment_count:mapped,unmapped_target_assignment_count:rows.length-mapped,rows,
      window_basis:'reported_run_start_half_open_utc',expected_spec_is_reviewed_mapping_declaration:true,
      original_file_contents_included:false,raw_run_contents_included:false,declared_time_only:true,...flags,...changes},'mapping_sha256');
  }
  function run(m,r,id,n,status='succeeded',spec=r.expected_reported_spec_sha256,outcome=true,attached=r.expected_reported_spec_sha256){
    return {reference:{deployment_id:r.deployment_id,run_id:id,run_sha256:n.toString(16).padStart(64,'0')},run_id:id,
      attribution:spec===null?'unknown':attached===null?'no_attached_design':spec===attached?'attached_design':'declared_other',
      started_at:utc(m.window_from_minute),finished_at:status==='running'?null:utc(m.window_from_minute+1),
      status,reported_spec_sha256:spec,outcome_reported_verified:outcome,step_count:0};
  }
  async function snapshot(m,r,runs,attached=r.expected_reported_spec_sha256){
    const sorted=runs.slice().sort((x,y)=>x.run_id<y.run_id?-1:1);
    const s=await L.collectRuntimeSnapshot(m,m.mapping_sha256,r.request_sha256,async()=>({
      format:'openworkgraph.retained-run-evidence.v1',deployment_id:r.deployment_id,attached_design_sha256:attached,population_sha256:p('d'),
      filters:L.runtimeFilters(m),matching_runs:runs.length,matching_steps:0,status_counts:Object.fromEntries(L.RUN_STATES.map(k=>[k,runs.filter(x=>x.status===k).length])),
      rows:sorted,offset:0,next_offset:null,reported_by_the_automation_not_verified_by_owg:true,execution_authorized:false,causal_claims:false,
      business_outcomes_verified:false,source_state_verified:false,runtime_contacted:false}),true);
    return {snapshot:s,snapshot_sha256:s.snapshot_sha256};
  }
  async function setup(){
    const a=await mapping(140,150),b=await mapping(155,175);
    const sa=await snapshot(a,row,[run(a,row,'earlier_a',1),run(a,row,'earlier_b',2,'failed',p('a'),false)]);
    const sb=await snapshot(b,row,[run(b,row,'later_a',3),run(b,row,'later_b',4,'succeeded',p('c'),true),
      run(b,row,'later_c',5,'handed_to_human',null,null)]);
    return {a,b,sa,sb};
  }
  const spec={reviewer_id:'comparison_reviewer',review_record_sha256:p('e'),declared_review_minute:180};
  async function compare(g,as=[g.sa],bs=[g.sb],s=spec,confirmed=true){
    return C.makeRuntimeComparison(g.a,g.a.mapping_sha256,as,g.b,g.b.mapping_sha256,bs,s,confirmed);
  }
  async function verify(v,g,as=[g.sa],bs=[g.sb]){
    return C.verifyRuntimeComparison(v,v.comparison_sha256,g.a,g.a.mapping_sha256,as,g.b,g.b.mapping_sha256,bs);
  }
  const metric=(r,k,expected=false)=>(expected?r.expected_spec_metrics:r.all_reported_metrics).find(x=>x.metric===k);
  async function repin(v,changes){const body={...v,...changes};delete body.comparison_sha256;return S.seal(body.format,Object.fromEntries(Object.entries(body).filter(([k])=>k!=='format')),'comparison_sha256');}
  return [
    ['complete selected denominator with exact unequal-window rates and shares',async()=>{
      const g=await setup(),v=await compare(g),r=v.rows[0];
      assert.equal(v.selected_target_count,2);assert.equal(v.state_counts.compared_retained_reports,1);assert.equal(v.state_counts.both_not_collected,1);
      assert.equal(v.rows[1].earlier,null);assert.equal(v.rows[1].later,null);assert.equal(v.rows[1].all_reported_metrics,null);
      assert.equal(v.gap_minutes,5);assert.equal(v.equal_window_duration,false);
      assert.deepEqual(metric(r,'all_reported_runs').per_minute_change,{numerator:-1,denominator:20});
      assert.deepEqual(metric(r,'status_succeeded').share_change,{numerator:1,denominator:6});
      assert.deepEqual(metric(r,'expected_spec').share_change,{numerator:-2,denominator:3});
      assert.deepEqual(metric(r,'status_succeeded',true).share_change,{numerator:1,denominator:2});
      assert.equal(v.earlier_known_retained_run_count,2);assert.equal(v.later_known_retained_run_count,3);
      assert.equal(v.business_outcome_verified,false);assert.equal(v.causal_effect_verified,false);
      assert.equal(v.original_fleet_scope_reconstructed,false);assert(!S.canonical(v).includes('earlier_a'));
      await verify(v,g);
    }],
    ['empty retained population differs from an uncollected target',async()=>{
      const g=await setup(),zero=await snapshot(g.a,row,[]),v=await compare(g,[zero]);
      const r=v.rows[0];assert.equal(r.state,'compared_retained_reports');assert.equal(r.earlier.retained_run_count,0);
      assert.equal(metric(r,'all_reported_runs').earlier_share,null);assert.equal(metric(r,'all_reported_runs').share_change,null);
      assert.deepEqual(metric(r,'all_reported_runs').per_minute_change,{numerator:3,denominator:20});
      const missing=await compare(g,[]);assert.equal(missing.rows[0].state,'earlier_not_collected');assert.equal(missing.rows[0].earlier,null);
      assert.equal((await compare(g,[g.sa],[])).rows[0].state,'later_not_collected');
    }],
    ['no expected-spec denominator yields unknown expected-spec shares',async()=>{
      const g=await setup(),s=await snapshot(g.b,row,[run(g.b,row,'other',5,'succeeded',p('c'))]),v=await compare(g,[g.sa],[s]);
      assert.equal(v.rows[0].later.expected_spec_run_count,0);assert.equal(metric(v.rows[0],'status_succeeded',true).later_share,null);
    }],
    ['exact lineage and disjoint ordered windows required',async()=>{
      const g=await setup();
      for(const b of [await mapping(149,175),await mapping(140,145),await mapping(155,175,[{...row,desired_skill_sha256:p('0')},second]),
        await mapping(155,175,[row,second],{fleet_scope_sha256:p('0')}),await mapping(155,175,[row])]){
        await assert.rejects(()=>compare({...g,b},[],[]));
      }
      const adjacent=await mapping(150,160);assert.equal((await compare({...g,b:adjacent},[],[])).gap_minutes,0);
    }],
    ['remapping, expected spec changes and explicit unmapped not comparable',async()=>{
      const g=await setup(),a=await mapping(140,150,[row,unmapped(second)]);
      const b=await mapping(155,175,[{...row,expected_reported_spec_sha256:p('c')},unmapped(second)]);
      const v=await compare({...g,a,b},[],[]);
      assert.equal(v.rows[0].state,'mapping_changed');assert.equal(v.rows[1].state,'both_unmapped');
      assert.equal(v.rows[0].all_reported_metrics,null);
      const b2=await mapping(155,175,[unmapped(row),second]);
      assert.equal((await compare({...g,b:b2},[g.sa],[])).rows[0].state,'mapping_changed');
    }],
    ['duplicate run IDs or digests across windows suppress comparison',async()=>{
      const g=await setup();
      for(const s of [await snapshot(g.b,row,[run(g.b,row,'earlier_a',10)]),
        await snapshot(g.b,row,[run(g.b,row,'different',1)])]){
        const v=await compare(g,[g.sa],[s]),r=v.rows[0];
        assert.equal(r.state,'duplicate_run_identity');assert.equal(r.all_reported_metrics,null);
        assert.equal(v.cross_window_duplicate_deployments.length,1);
        assert.equal(r.duplicate_run_id_count+r.duplicate_run_digest_count,1);
      }
    }],
    ['cross-target remapping duplicate references retained separately',async()=>{
      const g=await setup(),x={...row,deployment_id:depB},y={...second,deployment_id:dep};
      const b=await mapping(155,175,[x,y]),s=await snapshot(b,y,[run(b,y,'earlier_a',1)]),
        v=await compare({...g,b},[g.sa],[s]);
      assert.equal(v.state_counts.mapping_changed,2);
      assert.equal(v.cross_window_duplicate_deployments[0].earlier_request_sha256,row.request_sha256);
      assert.equal(v.cross_window_duplicate_deployments[0].later_request_sha256,second.request_sha256);
    }],
    ['changed attached design remains visible without changing reviewed expected spec',async()=>{
      const g=await setup(),s=await snapshot(g.b,row,[run(g.b,row,'later',5,'succeeded',p('a'),true,p('c'))],p('c'));
      const v=await compare(g,[g.sa],[s]);
      assert.equal(v.rows[0].state,'compared_retained_reports');assert.equal(v.rows[0].attached_design_changed,true);
      assert.equal(v.rows[0].later.expected_spec_run_count,1);
    }],
    ['duplicate, wrong-window and stale independent snapshot pins refused',async()=>{
      const g=await setup();
      await assert.rejects(()=>compare(g,[g.sa,g.sa]));
      await assert.rejects(()=>compare(g,[g.sb]));
      await assert.rejects(()=>compare(g,[{...g.sa,snapshot_sha256:p('0')}]));
    }],
    ['confirmation and declared review chronology required',async()=>{
      const g=await setup();
      await assert.rejects(()=>compare(g,[g.sa],[g.sb],spec,false));
      await assert.rejects(()=>compare(g,[g.sa],[g.sb],{...spec,declared_review_minute:174}));
      await assert.rejects(()=>compare(g,[g.sa],[g.sb],{...spec,reviewer_id:'bad reviewer'}));
    }],
    ['selected external AI context omits unselected results and deployment identifiers',async()=>{
      const g=await setup(),v=await compare(g),b={early:g.a,earlyPin:g.a.mapping_sha256,earlySnapshots:[g.sa],
        late:g.b,latePin:g.b.mapping_sha256,lateSnapshots:[g.sb]};
      const declaration={reviewer_id:'improvement_reviewer',review_record_sha256:p('f'),declared_review_minute:181,
        selections:[{request_sha256:row.request_sha256,focus:'reported_status_distribution',selection_review_sha256:p('e')}]};
      const out=await C.makeRuntimeImprovementContext(b,v,v.comparison_sha256,declaration,true);
      assert.equal(out.selected_feedback_target_count,1);assert.equal(out.omitted_target_count,1);
      assert.equal(out.rows[0].state,'compared_retained_reports');assert.equal(out.original_evidence_and_reviewed_proposal_required,true);
      assert.equal(out.observed_event_citations_included,false);assert.equal(out.external_ai_invoked,false);
      assert.equal(out.execution_authorized,false);assert.equal(out.business_outcome_verified,false);
      assert(!S.canonical(out).includes('target_b'));assert(!S.canonical(out).includes(dep));assert(!S.canonical(out).includes('earlier_a'));
      await C.verifyRuntimeImprovementContext(out,out.feedback_sha256,b,v,v.comparison_sha256);
      const missing=await C.makeRuntimeImprovementContext(b,v,v.comparison_sha256,{...declaration,selections:[
        {request_sha256:second.request_sha256,focus:'reporting_coverage',selection_review_sha256:p('e')}]},true);
      assert.equal(missing.rows[0].state,'both_not_collected');assert.equal(missing.rows[0].earlier,null);
    }],
    ['external AI context requires explicit exact selection and original comparison',async()=>{
      const g=await setup(),v=await compare(g),b={early:g.a,earlyPin:g.a.mapping_sha256,earlySnapshots:[g.sa],
        late:g.b,latePin:g.b.mapping_sha256,lateSnapshots:[g.sb]};
      const rowSpec={request_sha256:row.request_sha256,focus:'source_outcome_evidence',selection_review_sha256:p('e')};
      const declaration={reviewer_id:'improvement_reviewer',review_record_sha256:p('f'),declared_review_minute:181,selections:[rowSpec]};
      const make=(spec=declaration,confirm=true,basis=b)=>C.makeRuntimeImprovementContext(basis,v,v.comparison_sha256,spec,confirm);
      for(const changes of [{selections:[]},{selections:[rowSpec,rowSpec]},{selections:[{...rowSpec,request_sha256:p('0')}]},
        {selections:[{...rowSpec,focus:'automatic_approve'}]},{declared_review_minute:179}]){
        await assert.rejects(()=>make({...declaration,...changes}));
      }
      await assert.rejects(()=>make(declaration,false));await assert.rejects(()=>make(declaration,true,{...b,earlySnapshots:[]}));
      const out=await make(),body={...out,company_approval_granted:true};delete body.feedback_sha256;
      const fake={...body,feedback_sha256:await S.digest(body)};
      await assert.rejects(()=>C.verifyRuntimeImprovementContext(fake,fake.feedback_sha256,b,v,v.comparison_sha256));
      await assert.rejects(()=>C.verifyRuntimeImprovementContext(out,out.feedback_sha256,{...b,lateSnapshots:[]},v,v.comparison_sha256));
    }],
    ['exact original inventory cannot be replaced by resealed report',async()=>{
      const g=await setup(),v=await compare(g);
      for(const changes of [{business_outcome_verified:true},{state_counts:{...v.state_counts,both_not_collected:0}},
        {rows:v.rows.map(r=>({...r,causal_effect_verified:true}))},{earlier_known_retained_run_count:0}]){
        const bad=await repin(v,changes);await assert.rejects(()=>verify(bad,g));
      }
      await assert.rejects(()=>verify(v,g,[]));
    }]
  ];
}
for(const [name,fn] of comparisonCases({S,L,C,assert}))test(name,fn);
