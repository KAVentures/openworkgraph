import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash,webcrypto} from 'node:crypto';
import {createObserver} from '../../shared/native_client_observation.mjs';
import {bundleBody} from '../../shared/native_client_observation_bundle.mjs';
import * as inspection from '../../dashboard/implementation_delivery_native_inspection.js';

if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});
const sha=text=>createHash('sha256').update(text,'utf8').digest('hex');

/* The fixture and test case runner are pure apart from the WebCrypto file
 * reads; all inputs are synthetic and use real exact-byte SHA-256. */
export function nativeInspectionCases({createObserver,bundleBody,inspection,sha,assert}){
  const c=createObserver(sha),p=n=>String(n).repeat(64);
  const id=n=>'00000000-0000-4000-8000-'+String(n).padStart(12,'0');
  const enc=new TextEncoder();
  const clone=x=>JSON.parse(c.canonical(x));
  function file(name,text){
    const bytes=enc.encode(text);
    return {name,size:bytes.byteLength,arrayBuffer:async()=>bytes.slice().buffer};
  }
  function pinned(body,key){
    return {...body,[key]:c.digest(body)};
  }
  function fixture({empty=false,missingOutput=false,planOverride=null,dev=false}={}){
    const skill='---\nname: demo\n---\nSynthetic skill only.';
    const task='/demo synthetic-input';
    const policy='{"policy":"synthetic only"}';
    const output='synthetic assistant result';
    const setup=pinned({format:'openworkgraph.native-skill-project-receipt.v1',operation:'review',
      package_sha256:p(1),packet_sha256:p(2),proposal_sha256:p(3),skill_relative_path:'.claude/skills/demo/SKILL.md',
      skill_sha256:sha(skill),exact_installed_file_checked:true,skill_present_after_operation:true,
      project_isolation_verified:false,client_discovery_verified:false,skill_invocation_verified:false,
      client_permissions_verified:false,deployment_verified:false,business_outcome_verified:false,execution_authorized:false},'receipt_sha256');
    const setupJson=JSON.stringify(setup,null,2);
    let plan=c.prepare({capture_id:id(1),declared_client_version:'2.1.400',
      setup,setup_pin:setup.receipt_sha256,setup_file_sha256:sha(setupJson),
      installed_skill_sha256:sha(skill),project_path:'/private/project',
      task_text:task,task_sha256:sha(task),policy_record_sha256:sha(policy),
      reviewed_tool_names:['Read'],prepared_at_ms:1000,confirm_isolated:true});
    if(planOverride){
      const body=Object.fromEntries(Object.entries(plan).filter(([k])=>k!=='plan_sha256'));
      plan=pinned({...body,...planOverride},'plan_sha256');
    }
    function event(type,n,detail={}){
      return c.record(plan,plan.plan_sha256,{
        hook_event_name:type,session_id:'private-session',permission_mode:'default',
        cwd:'/private/project',...detail
      },{event_id:id(n),observed_at_ms:1000+n,resolved_cwd:'/private/project',payload_sha256:p(9)});
    }
    const events=empty?[]:[
      event('SessionStart',2,{source:'startup'}),
      event('UserPromptExpansion',3,{command_name:'demo',command_source:'projectSettings',expansion_type:'slash_command',prompt:task}),
      event('UserPromptSubmit',4,{prompt:'private expanded prompt'}),
      event('PreToolUse',5,{tool_name:dev?'Bash':'Read',tool_use_id:'private-call',tool_input:{path:'secret'}}),
      event('PostToolUse',6,{tool_name:dev?'Bash':'Read',tool_use_id:'private-call',tool_response:'private tool result'}),
      event('Stop',7,{last_assistant_message:output,stop_hook_active:false}),
      event('SessionEnd',8,{reason:'prompt_input_exit'})
    ];
    const final={closed_at_ms:1100,installed_skill_sha256_after:sha(skill),
      output_file_sha256:missingOutput?null:sha(output),operator_confirmed_session_closed:true};
    const review=c.review(plan,plan.plan_sha256,events,final),reviewJson=c.canonical(review)+'\n';
    const reviewFilePin=sha(reviewJson);
    const originalFiles={setup:file('setup.json',setupJson),skill:file('SKILL.md',skill),task:file('task.txt',task),
      policy:file('policy.json',policy),output:missingOutput?null:file('output.txt',output)};
    const spec={planFile:file('plan.json',c.canonical(plan)+'\n'),planPin:plan.plan_sha256,
      reviewFile:file('review.json',reviewJson),reviewPin:review.review_sha256,reviewFilePin,
      eventFiles:events.map(e=>file(e.event_id+'.json',c.canonical(e)+'\n')),originalFiles,confirmed:true};
    const bundle=pinned(bundleBody(c.canonical,{plan,events,review,reviewJson,reviewFileSha:reviewFilePin}),'bundle_sha256');
    const portable={bundleFile:file('bundle.json',c.canonical(bundle)+'\n'),bundlePin:bundle.bundle_sha256,
      planPin:spec.planPin,reviewPin:spec.reviewPin,reviewFilePin,originalFiles,confirmed:true};
    return {plan,events,review,reviewJson,setup,setupJson,skill,task,policy,output,spec,bundle,portable,event,final};
  }
  function repin(value,key,overrides){
    const body=Object.fromEntries(Object.entries(value).filter(([k])=>k!==key));
    return pinned({...body,...overrides},key);
  }
  function portableWith(f,bundle){
    return {...f.portable,bundleFile:file('bundle.json',c.canonical(bundle)+'\n'),bundlePin:bundle.bundle_sha256};
  }
  function packet(f,overrides={}){
    const body={format:'openworkgraph.implementation-delivery-review-packet.v1',
      items:[{blind_id:'blind_item_1',reference_description:'Synthetic opportunity',importance:'critical',
        artifact_pins:{reviewed_spec_sha256:p(1),skill_sha256:f.plan.skill_sha256,
          client_setup_sha256:f.plan.setup_file_sha256,invocation_sha256:f.spec.reviewFilePin,
          output_sha256:f.review.final.output_file_sha256||p(4),source_check_sha256:p(5),
          source_state_sha256:p(6),acceptance_rubric_sha256:p(7),...overrides}}],
      arm_labels_removed:true,private_mapping_included:false,blinding_verified:false,
      execution_authorized:false,external_sharing_authorized:false};
    return pinned(body,'packet_sha256');
  }
  function bind(r,pack,overrides={}){
    return inspection.bindAcceptanceInspection({receipt:r,receiptPin:r.inspection_sha256,
      packet:pack,packetPin:pack.packet_sha256,blindId:'blind_item_1',confirmed:true,...overrides});
  }
  return [
    ['complete exact individual review, no new authority',async()=>{
      const f=fixture(),r=await inspection.inspectLocalObservation(f.spec);
      assert.equal(r.event_count,7);
      assert.equal(r.observation_status,'consistent_retained_observations');
      assert.equal(r.retained_inventory_recomputed,true);
      assert.equal(r.exact_output_bytes_match_observed_stop,true);
      assert.equal(r.all_original_artifacts_matched,true);
      assert.equal(r.tool_call_counts.paired_success_signals,1);
      assert.equal(r.invocation_artifact_file_sha256,f.spec.reviewFilePin);
      assert.equal(r.origin_verified,false);
      assert.equal(r.skill_invocation_verified,false);
      assert.equal(r.business_outcome_verified,false);
      assert.equal(r.execution_authorized,false);
      await inspection.inspectInspection(r,r.inspection_sha256);
      const raw=c.canonical(r);
      for(const secret of ['private-session','private-call','private/project','synthetic-input','synthetic assistant result','private expanded prompt','private tool result'])assert(!raw.includes(secret));
    }],
    ['individual event order independent, exact original byte digests retained',async()=>{
      const f=fixture(),a=await inspection.inspectLocalObservation(f.spec);
      const b=await inspection.inspectLocalObservation({...f.spec,eventFiles:f.spec.eventFiles.slice().reverse()});
      assert.equal(a.inspection_sha256,b.inspection_sha256);
    }],
    ['portable review equals individual review, exact original invocation bytes',async()=>{
      const f=fixture(),a=await inspection.inspectLocalObservation(f.spec);
      const b=await inspection.inspectPortableObservation(f.portable);
      assert.equal(a.inspection_sha256,b.inspection.inspection_sha256);
      assert.equal(b.bundle_sha256,f.bundle.bundle_sha256);
      assert.equal(b.bundle_file_sha256,sha(c.canonical(f.bundle)+'\n'));
      assert.equal(b.inspection.invocation_artifact_file_sha256,f.spec.reviewFilePin);
    }],
    ['empty observation inventory is not success',async()=>{
      const f=fixture({empty:true}),r=await inspection.inspectLocalObservation(f.spec);
      assert.equal(r.event_count,0);
      assert.equal(r.observation_status,'incomplete_observation');
      assert.equal(r.matching_project_command_expansions,0);
      const b=await inspection.inspectPortableObservation(f.portable);
      assert.equal(b.inspection.inspection_sha256,r.inspection_sha256);
    }],
    ['tool deviation remains explicit, not filtered by reviewed tool inventory',async()=>{
      const f=fixture({dev:true}),r=await inspection.inspectLocalObservation(f.spec);
      assert.equal(r.observation_status,'observed_deviations');
      assert(r.observed_deviations.includes('tool_outside_reviewed_inventory_observed'));
      assert.equal(r.execution_authorized,false);
    }],
    ['omitted originals remain missing even with matching Stop digest',async()=>{
      const f=fixture(),r=await inspection.inspectLocalObservation({...f.spec,
        originalFiles:Object.fromEntries(Object.keys(f.spec.originalFiles).map(k=>[k,null]))});
      assert.equal(r.all_original_artifacts_matched,false);
      assert.equal(r.exact_output_bytes_match_observed_stop,true);
      assert(r.original_artifacts.every(x=>x.status==='not_supplied'&&x.bytes===null));
      await inspection.inspectInspection(r,r.inspection_sha256);
    }],
    ['unavailable original output pin is distinct from original not supplied',async()=>{
      const f=fixture({missingOutput:true}),r=await inspection.inspectLocalObservation(f.spec);
      assert.equal(r.original_artifacts.find(x=>x.artifact==='output').status,'no_retained_pin');
      assert.equal(r.exact_output_bytes_match_observed_stop,false);
      assert.equal(r.observation_status,'incomplete_observation');
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,originalFiles:{...f.spec.originalFiles,output:file('other.txt','other')}}));
    }],
    ['each independently retained pin required',async()=>{
      const f=fixture();
      for(const key of ['planPin','reviewPin','reviewFilePin'])await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,[key]:p(0)}));
      await assert.rejects(()=>inspection.inspectPortableObservation({...f.portable,bundlePin:p(0)}));
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,confirmed:false}));
    }],
    ['changed raw review bytes rejected even if canonical review matches',async()=>{
      const f=fixture();
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,reviewFile:file('review.json',JSON.stringify(f.review,null,2))}));
    }],
    ['omitted, duplicated and unexpected event files refuse recomputation',async()=>{
      const f=fixture();
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,eventFiles:f.spec.eventFiles.slice(1)}));
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,eventFiles:[...f.spec.eventFiles,f.spec.eventFiles[0]]}));
      const event=f.event('SessionEnd',9,{reason:'other'});
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,eventFiles:[...f.spec.eventFiles,file(event.event_id+'.json',c.canonical(event))]}));
    }],
    ['renamed event, duplicate decoded JSON keys and tampered event refused',async()=>{
      const f=fixture(),event=f.events[0],rest=f.spec.eventFiles.slice(1);
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,eventFiles:[file(id(99)+'.json',c.canonical(event)),...rest]}));
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,eventFiles:[file(event.event_id+'.json',c.canonical(event).replace(/^\{/,'{"event_id":"other",')),...rest]}));
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,eventFiles:[file(event.event_id+'.json',c.canonical({...event,project_matches:false})),...rest]}));
    }],
    ['changed exact setup, skill, task, policy or output refuse review',async()=>{
      const f=fixture();
      for(const key of ['skill','task','policy','output'])await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,originalFiles:{...f.spec.originalFiles,[key]:file('changed.txt','changed')}}));
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,originalFiles:{...f.spec.originalFiles,setup:file('setup.json',JSON.stringify(f.setup))}}));
    }],
    ['independently repinned inconsistent setup lineage refuses review',async()=>{
      const f=fixture({empty:true,planOverride:{package_sha256:p(0)}});
      await assert.rejects(()=>inspection.inspectLocalObservation(f.spec));
    }],
    ['file and event budgets checked before reading oversized inventory',async()=>{
      const f=fixture();let reads=0;
      const oversized={name:id(99)+'.json',size:64*1024+1,arrayBuffer:async()=>{reads++;throw Error('must not read');}};
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,eventFiles:[oversized]}));
      assert.equal(reads,0);
      await assert.rejects(()=>inspection.inspectLocalObservation({...f.spec,eventFiles:new Array(2001).fill(oversized)}));
      assert.equal(reads,0);
      await assert.rejects(()=>inspection.inspectPortableObservation({...f.portable,bundleFile:{name:'large.json',size:16*1024*1024+1,arrayBuffer:async()=>{reads++;throw Error('must not read');}}}));
      assert.equal(reads,0);
    }],
    ['repinned bundle with private configuration or authority flags refused',async()=>{
      const f=fixture();
      for(const over of [{private_configuration_included:true},{execution_authorized:true},{external_sharing_authorized:true},{private_config:{path:'secret'}}]){
        const bundle=repin(f.bundle,'bundle_sha256',over);
        await assert.rejects(()=>inspection.inspectPortableObservation(portableWith(f,bundle)));
      }
    }],
    ['repinned bundle with changed original review bytes or event order refused',async()=>{
      const f=fixture();
      const reformatted=repin(f.bundle,'bundle_sha256',{review_json:JSON.stringify(f.review,null,2)});
      await assert.rejects(()=>inspection.inspectPortableObservation(portableWith(f,reformatted)));
      const reordered=repin(f.bundle,'bundle_sha256',{events:f.bundle.events.slice().reverse()});
      await assert.rejects(()=>inspection.inspectPortableObservation(portableWith(f,reordered)));
    }],
    ['repinned altered event payload cannot substitute for original review inventory',async()=>{
      const f=fixture(),e=f.bundle.events[0],changed=repin(e,'event_sha256',{project_matches:false});
      const altered=repin(f.bundle,'bundle_sha256',{events:[changed,...f.bundle.events.slice(1)]});
      await assert.rejects(()=>inspection.inspectPortableObservation(portableWith(f,altered)));
    }],
    ['portable envelope never imports original files or private paths',async()=>{
      const f=fixture(),raw=c.canonical(f.bundle);
      assert.equal(f.bundle.private_configuration_included,false);
      assert.equal(f.bundle.raw_hook_payloads_included,false);
      assert.equal(f.bundle.original_business_artifacts_included,false);
      for(const secret of ['private/project','private-session','private-call','synthetic-input','synthetic assistant result','synthetic skill only','private expanded prompt'])assert(!raw.includes(secret));
    }],
    ['exact acceptance item binding is not a grade',async()=>{
      const f=fixture(),r=await inspection.inspectLocalObservation(f.spec),pack=packet(f);
      const b=await bind(r,pack);
      assert.equal(b.all_acceptance_invocation_artifacts_matched,true);
      assert.equal(b.packet_sha256,pack.packet_sha256);
      assert.equal(b.automatic_grade_performed,false);
      assert.equal(b.blindness_guaranteed,false);
      assert.equal(b.execution_authorized,false);
      assert.equal(b.business_outcome_verified,false);
      await inspection.inspectBinding(b,b.binding_sha256,r,r.inspection_sha256,pack,pack.packet_sha256);
    }],
    ['acceptance binding refuses wrong original artifact pin or item',async()=>{
      const f=fixture(),r=await inspection.inspectLocalObservation(f.spec);
      for(const key of ['invocation_sha256','skill_sha256','client_setup_sha256','output_sha256'])await assert.rejects(()=>bind(r,packet(f,{[key]:p(0)})));
      await assert.rejects(()=>bind(r,packet(f),{blindId:'other_item'}));
      await assert.rejects(()=>bind(r,packet(f),{confirmed:false}));
    }],
    ['binding with missing supplied originals does not claim complete matching',async()=>{
      const f=fixture(),r=await inspection.inspectLocalObservation({...f.spec,originalFiles:{...f.spec.originalFiles,setup:null}});
      const b=await bind(r,packet(f));
      assert.equal(b.all_acceptance_invocation_artifacts_matched,false);
      assert.equal(b.retained_inventory_recomputed,true);
    }],
    ['no original output pin cannot be bound to a different acceptance output',async()=>{
      const f=fixture({missingOutput:true}),r=await inspection.inspectLocalObservation(f.spec);
      await assert.rejects(()=>bind(r,packet(f)));
    }],
    ['re-pinned receipt with authority or inconsistent coverage is rejected',async()=>{
      const f=fixture(),r=await inspection.inspectLocalObservation(f.spec);
      for(const over of [{business_outcome_verified:true},{execution_authorized:true},{event_count:8},{all_original_artifacts_matched:false},{observation_status:'incomplete_observation'}]){
        const changed=repin(r,'inspection_sha256',over);
        await assert.rejects(()=>inspection.inspectInspection(changed,changed.inspection_sha256));
      }
    }],
    ['re-pinned binding cannot transfer to another item or grade authority',async()=>{
      const f=fixture(),r=await inspection.inspectLocalObservation(f.spec),pack=packet(f),b=await bind(r,pack);
      const tampered=repin(b,'binding_sha256',{automatic_grade_performed:true});
      await assert.rejects(()=>inspection.inspectBinding(tampered,tampered.binding_sha256,r,r.inspection_sha256,pack,pack.packet_sha256));
    }]
  ];
}
for(const [name,fn] of nativeInspectionCases({createObserver,bundleBody,inspection,sha,assert})){
  test(name,fn);
}
