import {test} from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as source from '../../dashboard/implementation_delivery_source_inspection.js';
import * as s from '../../dashboard/implementation_delivery_study.js';

if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function sourceInspectionCases({source,s,assert}){
  const p=n=>String(n).repeat(64),ref='owg:r:'+'a'.repeat(32),encoder=new TextEncoder();
  const clone=v=>JSON.parse(s.canonical(v));
  function file(name,value,raw=false){
    const text=raw?value:JSON.stringify(value,null,2)+'\n';
    const bytes=encoder.encode(text);
    return {name,size:bytes.byteLength,arrayBuffer:async()=>bytes.slice().buffer};
  }
  async function filePin(f){
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await f.arrayBuffer())),b=>b.toString(16).padStart(2,'0')).join('');
  }
  async function repin(value,key,overrides){
    const {format,...rest}=Object.fromEntries(Object.entries(value).filter(([k])=>k!==key));
    return s.seal(format,{...rest,...overrides},key);
  }
  async function fixture(opts={}){
    const operation=opts.operation||'stripe_invoice_paid',unknown=!!opts.unknown,
      types={
        stripe_invoice_paid:['stripe_invoice','stripe','invoice','paid','open'],
        stripe_refund_processor_succeeded:['stripe_refund','stripe','refund','succeeded','pending'],
        github_pr_merged:['github_pull_request','github','pull_request','merged','open'],
        jira_issue_resolved:['jira_issue','jira','issue','done','new']
      };
    const [type,provider,kind,state,before]=types[operation];
    const receipt={format:'openworkgraph.source-operation-receipt.v1',resource_ref:ref,expected_operation:operation,
      availability:unknown?'unknown':'source_reported',operation_verified:!unknown,
      business_objective_verified:false,customer_outcome_verified:false,agent_caused_operation_verified:false,
      agent_execution_authorized:false,read_only:true,...(unknown?{reason:'provider_state_not_expected_operation'}:{
        provider,provider_record_kind:kind,provider_reported_state:state,
        verified_at:'2026-11-28T12:00:00.123456+00:00',verification_scope:'authenticated_source_provider_operational_state',
        no_customer_identity_or_native_record_id_included:true})};
    const run=opts.run?{deployment_id:'dep_'+'b'.repeat(16),run_id:'private-run-123',run_status:'completed',
      run_started_at:'2026-11-28T11:00:00+00:00',run_finished_at:'2026-11-28T11:59:00+00:00',
      run_reported_spec_sha256:p(1),attribution:'run_report_declared_exact_project_specification'}:null;
    const doc={format:'openworkgraph.project-source-check-export.v1',project_id:'project_123',idea_id:'idea_123',
      idea_revision_at_check:opts.older?1:2,process_reference:{workflow_id:'wf_123',revision:1,content_sha256:p(2)},
      spec_sha256:p(1),terminal_activity_id:'terminal_1',checked_at:'2026-11-28T12:01:00+00:00',
      association_basis:run?'user_selected_project_run_expectation_and_exact_observed_record':'user_selected_project_expectation_and_exact_observed_record',
      ...(run?{run_reference:run}:{}),receipt,receipt_body_persisted:false,agent_caused_operation_verified:false,
      business_objective_verified:false,reported_run_case_identity_verified:false,artifact_execution_verified:false,execution_authorized:false,
      ...opts.document};
    const sourceFile=file('original-source.json',doc),sourcePin=await filePin(sourceFile);
    const decl={expected_idea_revision:2,cases:[
      {case_id:'case_exact',terminal_activity_id:'terminal_1',expected_operation:operation,resource_ref:ref,document_sha256:sourcePin},
      {case_id:'case_missing',terminal_activity_id:'terminal_1',expected_operation:operation,resource_ref:null,document_sha256:null}]};
    const needsReview=opts.needsReview??!!opts.older;
    const row={case_id:'case_exact',document_sha256:sourcePin,status:unknown?'historical_operation_not_established':'historical_operation_reported_verified',
      historical_operation_reported_verified:!unknown,local_reference_needs_review:needsReview,
      run_attribution_status:opts.runStatus||(run?'retained_run_snapshot_matches':'no_run_selected_at_export')};
    const report=await s.seal('openworkgraph.project-source-cohort-review.v1',{
      idea_id:'idea_123',project_id:'project_123',idea_revision:2,spec_sha256:p(1),
      declaration_sha256:await s.digest(decl.cases),case_count:2,
      historical_operation_reported_verified_count:unknown?0:1,historical_operation_not_established_count:unknown?1:0,
      missing_document_count:1,local_reference_needs_review_count:needsReview?1:0,
      cases:[row,{case_id:'case_missing',document_sha256:null,status:'missing_document',historical_operation_reported_verified:null,local_reference_needs_review:null}],
      source_read_performed:false,review_persisted:false,snapshot_is_atomic_across_stores:false,
      case_association_verified:false,current_source_state_verified:false,business_outcomes_verified:false,execution_authorized:false
    },'review_sha256');
    const baseline={format:'openworkgraph.source-state-receipt.v1',resource_ref:ref,source_type:type,
      source_state_verified:true,verified_at:'2026-11-28T11:00:00.123456+00:00',reason:'source_state_reported',read_only:true,
      verification_scope:'authenticated_provider_current_record_state',source_status_refresh_requested:true,
      case_association_verified:false,historical_case_facts_verified:false,business_policy_compliance_verified:false,
      business_outcomes_verified:false,agent_execution_authorized:false,
      provider,provider_record_kind:kind,provider_reported_state:before,...opts.baseline};
    const baselineFile=file('baseline.json',baseline),baselinePin=await filePin(baselineFile);
    const packet=await s.seal('openworkgraph.implementation-delivery-review-packet.v1',{
      items:[{blind_id:'blind_item_1',reference_description:'Synthetic opportunity',importance:'critical',
        artifact_pins:{reviewed_spec_sha256:p(3),skill_sha256:p(4),client_setup_sha256:p(5),invocation_sha256:p(6),output_sha256:p(7),
          source_check_sha256:sourcePin,source_state_sha256:baselinePin,acceptance_rubric_sha256:p(8)}}],
      arm_labels_removed:true,private_mapping_included:false,blinding_verified:false,execution_authorized:false,external_sharing_authorized:false
    },'packet_sha256');
    const spec={packet,packetPin:packet.packet_sha256,blindId:'blind_item_1',caseId:'case_exact',sourceFile,
      declarationFile:file('declaration.json',decl),reportFile:file('cohort.json',report),reportPin:report.review_sha256,
      baselineFile,confirmed:true};
    return {spec,packet,doc,receipt,decl,report,baseline,sourcePin,baselinePin,row};
  }
  async function reportSpec(f,overrides){
    const report=await repin(f.report,'review_sha256',overrides);
    return {...f.spec,reportFile:file('cohort.json',report),reportPin:report.review_sha256};
  }
  return [
    ['exact original project, cohort and frozen baseline pins; no new authority',async()=>{
      const f=await fixture(),r=await source.inspectLocalSourceEvidence(f.spec);
      assert.equal(r.source_check_file_sha256,f.sourcePin);
      assert.equal(r.frozen_source_state_file_sha256,f.baselinePin);
      assert.equal(r.source_evidence_status,'reported_expected_operation');
      assert.equal(r.baseline_comparison,'distinct_earlier_nonexpected_state');
      assert.equal(r.cohort_case_count,2);assert.equal(r.cohort_missing_document_count,1);
      assert.equal(r.exact_declared_source_check_bound,true);
      for(const field of ['source_read_performed','current_source_state_verified','source_report_origin_verified','local_reconciliation_origin_verified',
        'case_association_verified','business_outcome_verified','agent_causation_verified','automatic_grade_performed','execution_authorized'])assert.equal(r[field],false);
      await source.inspectSourceInspection(r,r.inspection_sha256,f.packet,f.packet.packet_sha256);
      for(const secret of [ref,'project_123','idea_123','case_exact','terminal_1','wf_123','2026-11-28T'])assert(!s.canonical(r).includes(secret));
    }],
    ['all four supported operation families match their exact original vocabulary',async()=>{
      for(const operation of ['github_pr_merged','stripe_invoice_paid','stripe_refund_processor_succeeded','jira_issue_resolved']){
        const f=await fixture({operation}),r=await source.inspectLocalSourceEvidence(f.spec);
        assert.equal(r.operation,operation);
        assert.equal(r.source_evidence_status,'reported_expected_operation');
        assert.equal(r.baseline_comparison,'distinct_earlier_nonexpected_state');
      }
    }],
    ['unknown post operation remains unknown, even with earlier baseline',async()=>{
      const f=await fixture({unknown:true}),r=await source.inspectLocalSourceEvidence(f.spec);
      assert.equal(r.source_evidence_status,'operation_not_established');
      assert.equal(r.baseline_comparison,'no_verified_post_state');
      assert.equal(r.historical_operation_reported_verified,false);
      assert.equal(r.cohort_unestablished_operation_count,1);
      await source.inspectSourceInspection(r,r.inspection_sha256,f.packet,f.packet.packet_sha256);
    }],
    ['missing optional baseline remains unavailable and does not change original frozen pin',async()=>{
      const f=await fixture(),r=await source.inspectLocalSourceEvidence({...f.spec,baselineFile:null});
      assert.equal(r.baseline_original_checked,false);
      assert.equal(r.baseline_comparison,'not_supplied');
      assert.equal(r.frozen_source_state_file_sha256,f.baselinePin);
    }],
    ['earlier baseline already in expected state cannot indicate observed change',async()=>{
      const f=await fixture({baseline:{provider_reported_state:'paid'}}),r=await source.inspectLocalSourceEvidence(f.spec);
      assert.equal(r.baseline_comparison,'baseline_already_expected');
      assert.equal(r.agent_causation_verified,false);
    }],
    ['unavailable source baseline cannot produce a state comparison',async()=>{
      const f=await fixture();
      const {provider,provider_record_kind,provider_reported_state,...rest}=f.baseline;
      const baseline={...rest,source_state_verified:false,verified_at:null,reason:'authenticated_source_state_unavailable'};
      const baselineFile=file('baseline.json',baseline);
      const packet=await repin(f.packet,'packet_sha256',{items:[{...f.packet.items[0],artifact_pins:{...f.packet.items[0].artifact_pins,source_state_sha256:await filePin(baselineFile)}}]});
      const r=await source.inspectLocalSourceEvidence({...f.spec,packet,packetPin:packet.packet_sha256,baselineFile});
      assert.equal(r.baseline_comparison,'source_state_unavailable');
    }],
    ['different exact record baseline is not substituted',async()=>{
      const f=await fixture({baseline:{resource_ref:'owg:r:'+'c'.repeat(32)}}),r=await source.inspectLocalSourceEvidence(f.spec);
      assert.equal(r.baseline_comparison,'different_record_or_source_type');
    }],
    ['same instant with different timezone and later nanosecond are not earlier',async()=>{
      for(const stamp of ['2026-11-28T13:00:00.123456+01:00','2026-11-28T12:00:00.123456001Z']){
        const f=await fixture({baseline:{verified_at:stamp}}),r=await source.inspectLocalSourceEvidence(f.spec);
        assert.equal(r.baseline_comparison,'baseline_not_earlier');
      }
    }],
    ['nanosecond earlier source comparison survives millisecond truncation',async()=>{
      const f=await fixture({baseline:{verified_at:'2026-11-28T12:00:00.123455999Z'}}),r=await source.inspectLocalSourceEvidence(f.spec);
      assert.equal(r.baseline_comparison,'distinct_earlier_nonexpected_state');
      assert.equal(source.sourceInstant('2026-11-28T12:00:00.123456Z')-source.sourceInstant('2026-11-28T12:00:00.123455999Z'),1n);
    }],
    ['strict timestamp parser rejects calendar rollover, missing zone and invalid offset',async()=>{
      for(const stamp of ['2026-02-29T12:00:00Z','2026-11-31T12:00:00Z','2026-11-28T24:00:00Z','2026-11-28T12:00:60Z','2026-11-28T12:00:00','2026-11-28T12:00:00+24:00','2026-11-28T12:00:00+00:60','0000-11-28T12:00:00Z']){
        assert.throws(()=>source.sourceInstant(stamp));
      }
      assert.equal(source.sourceInstant('2024-02-29T12:00:00Z'),source.sourceInstant('2024-02-29T07:00:00-05:00'));
    }],
    ['older retained project revision remains flagged',async()=>{
      const f=await fixture({older:true}),r=await source.inspectLocalSourceEvidence(f.spec);
      assert.equal(r.source_evidence_status,'retained_reference_needs_review');
      assert.equal(r.historical_operation_reported_verified,true);
      assert.equal(r.retained_reference_needs_review,true);
      assert.equal(r.cohort_local_reference_review_count,1);
    }],
    ['older project revision cannot be made current by re-pinning report',async()=>{
      const f=await fixture({older:true,needsReview:false});
      await assert.rejects(()=>source.inspectLocalSourceEvidence(f.spec));
    }],
    ['declared matching and changed run status remain explicit; no run identity claim',async()=>{
      const f=await fixture({run:true}),r=await source.inspectLocalSourceEvidence(f.spec);
      assert.equal(r.run_reconciliation_status,'retained_run_snapshot_matches');
      assert.equal(r.case_association_verified,false);
      const stale=await fixture({run:true,runStatus:'retained_run_snapshot_changed',needsReview:true}),r2=await source.inspectLocalSourceEvidence(stale.spec);
      assert.equal(r2.source_evidence_status,'retained_reference_needs_review');
      assert.equal(r2.run_reconciliation_status,'retained_run_snapshot_changed');
      assert(!s.canonical(r2).includes('private-run-123'));
    }],
    ['changed or absent run reconciliation cannot be silently promoted',async()=>{
      for(const opts of [{run:true,runStatus:'retained_run_snapshot_changed',needsReview:false},
        {run:true,runStatus:'no_run_selected_at_export'},{runStatus:'retained_run_snapshot_matches'}]){
        const f=await fixture(opts);await assert.rejects(()=>source.inspectLocalSourceEvidence(f.spec));
      }
    }],
    ['exact packet pin, explicit confirmation and declared case required',async()=>{
      const f=await fixture();
      for(const overrides of [{packetPin:p(0)},{reportPin:p(0)},{confirmed:false},{blindId:'other_blind'},{caseId:'case_missing'},{caseId:'case_unknown'}]){
        await assert.rejects(()=>source.inspectLocalSourceEvidence({...f.spec,...overrides}));
      }
    }],
    ['source bytes and frozen baseline bytes cannot be substituted or reformatted',async()=>{
      const f=await fixture();
      await assert.rejects(()=>source.inspectLocalSourceEvidence({...f.spec,sourceFile:file('source.json',s.canonical(f.doc),true)}));
      await assert.rejects(()=>source.inspectLocalSourceEvidence({...f.spec,baselineFile:file('baseline.json',s.canonical(f.baseline),true)}));
      const other=await fixture({operation:'github_pr_merged'});
      await assert.rejects(()=>source.inspectLocalSourceEvidence({...f.spec,sourceFile:other.spec.sourceFile}));
    }],
    ['mismatched project, spec or declared record refused even under freshly pinned report',async()=>{
      const f=await fixture();
      for(const overrides of [{project_id:'project_other'},{idea_id:'idea_other'},{spec_sha256:p(0)}]){
        const spec=await reportSpec(f,overrides);await assert.rejects(()=>source.inspectLocalSourceEvidence(spec));
      }
      for(const d of [{resource_ref:'owg:r:'+'c'.repeat(32)},{terminal_activity_id:'different_terminal'},{expected_operation:'github_pr_merged'}]){
        const decl={...f.decl,cases:[{...f.decl.cases[0],...d},f.decl.cases[1]]};
        const spec=await reportSpec(f,{declaration_sha256:await s.digest(decl.cases)});
        await assert.rejects(()=>source.inspectLocalSourceEvidence({...spec,declarationFile:file('decl.json',decl)}));
      }
    }],
    ['duplicate and reordered cohort inventory, wrong aggregate or missing status refused',async()=>{
      const f=await fixture();
      for(const over of [{cases:[f.report.cases[0],f.report.cases[0]]},{cases:f.report.cases.slice().reverse()},
        {missing_document_count:0},{case_count:1},{local_reference_needs_review_count:1}]){
        const spec=await reportSpec(f,over);await assert.rejects(()=>source.inspectLocalSourceEvidence(spec));
      }
      const decl={...f.decl,cases:[f.decl.cases[0],{...f.decl.cases[0],case_id:'case_other'}]};
      assert.throws(()=>source.inspectDeclaration(decl));
    }],
    ['re-pinned cohort and original cannot disagree on reported operation status',async()=>{
      const f=await fixture(),row={...f.row,historical_operation_reported_verified:false,status:'historical_operation_not_established'};
      const spec=await reportSpec(f,{cases:[row,f.report.cases[1]],historical_operation_reported_verified_count:0,historical_operation_not_established_count:1});
      await assert.rejects(()=>source.inspectLocalSourceEvidence(spec));
    }],
    ['original receipt cannot elevate source operation into business, customer or agent authority',async()=>{
      const f=await fixture();
      for(const over of [{business_objective_verified:true},{customer_outcome_verified:true},{agent_caused_operation_verified:true},{agent_execution_authorized:true},
        {provider:'github'},{provider_reported_state:'open'},{read_only:false},{verification_scope:'business_outcome'}]){
        assert.throws(()=>source.inspectOperationReceipt({...f.receipt,...over}));
      }
      assert.throws(()=>source.inspectProjectExport({...f.doc,execution_authorized:true}));
      assert.throws(()=>source.inspectProjectExport({...f.doc,checked_at:'2026-11-28T11:00:00Z'}));
    }],
    ['cohort and frozen baseline authority flags cannot be escalated',async()=>{
      const f=await fixture();
      for(const over of [{business_outcomes_verified:true},{current_source_state_verified:true},{case_association_verified:true},{source_read_performed:true}]){
        const spec=await reportSpec(f,over);await assert.rejects(()=>source.inspectLocalSourceEvidence(spec));
      }
      for(const over of [{business_policy_compliance_verified:true},{agent_execution_authorized:true},{source_status_refresh_requested:false},{provider_record_kind:'refund'}]){
        assert.throws(()=>source.inspectBaseline({...f.baseline,...over}));
      }
    }],
    ['strict JSON duplicate decoded keys and file budget reject before reading oversized evidence',async()=>{
      const f=await fixture();let reads=0;
      const huge={name:'huge.json',size:65537,arrayBuffer:async()=>{reads++;throw Error('must not read');}};
      await assert.rejects(()=>source.inspectLocalSourceEvidence({...f.spec,sourceFile:huge}));
      assert.equal(reads,0);
      const duplicate=file('cohort.json',s.canonical(f.report).replace(/^\{/,'{"format":"other",'),true);
      await assert.rejects(()=>source.inspectLocalSourceEvidence({...f.spec,reportFile:duplicate}));
    }],
    ['re-pinned inspection cannot substitute packet, source pin, baseline or authority',async()=>{
      const f=await fixture(),r=await source.inspectLocalSourceEvidence(f.spec);
      for(const over of [{packet_sha256:p(0)},{source_check_file_sha256:p(0)},{frozen_source_state_file_sha256:p(0)},
        {business_outcome_verified:true},{automatic_grade_performed:true},{blind_id:'other'},{source_evidence_status:'operation_not_established'},
        {baseline_original_checked:false},{cohort_case_count:0},{cohort_missing_document_count:2}]){
        const changed=await repin(r,'inspection_sha256',over);
        await assert.rejects(()=>source.inspectSourceInspection(changed,changed.inspection_sha256,f.packet,f.packet.packet_sha256));
      }
    }]
  ];
}
for(const [name,fn] of sourceInspectionCases({source,s,assert}))test(name,fn);
