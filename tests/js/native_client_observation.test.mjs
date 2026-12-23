import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createObserver} from '../../shared/native_client_observation.mjs';
function contractTests(factory,sha,assert) {
  const c=factory(sha),p=n=>String(n).repeat(64),id=n=>`00000000-0000-4000-8000-${String(n).padStart(12,'0')}`;
  function setup(over={}){
    const b={format:'openworkgraph.native-skill-project-receipt.v1',operation:'review',package_sha256:p(1),packet_sha256:p(2),proposal_sha256:p(3),skill_relative_path:'.claude/skills/demo/SKILL.md',skill_sha256:p(4),exact_installed_file_checked:true,skill_present_after_operation:true,project_isolation_verified:false,client_discovery_verified:false,skill_invocation_verified:false,client_permissions_verified:false,deployment_verified:false,business_outcome_verified:false,execution_authorized:false,...over};
    return {...b,receipt_sha256:c.digest(b)};
  }
  function prepare(over={}){
    const r=setup();
    return c.prepare({capture_id:id(1),declared_client_version:'2.1.400',setup:r,setup_pin:r.receipt_sha256,setup_file_sha256:p(5),installed_skill_sha256:p(4),project_path:'/private/project',task_text:'/demo synthetic input',task_sha256:sha('/demo synthetic input'),policy_record_sha256:p(6),reviewed_tool_names:['Read'],prepared_at_ms:100,confirm_isolated:true,...over});
  }
  const plan=prepare(),pin=plan.plan_sha256;
  function event(type,n,fields={},meta={},other=plan){
    return c.record(other,other.plan_sha256,{hook_event_name:type,session_id:'private-session',permission_mode:'default',cwd:'/private/project',...fields},{event_id:id(n),observed_at_ms:100+n,resolved_cwd:'/private/project',payload_sha256:p(7),...meta});
  }
  const start=event('SessionStart',2,{source:'startup'});
  const expansion=event('UserPromptExpansion',3,{command_name:'demo',command_source:'projectSettings',expansion_type:'slash_command',prompt:'/demo synthetic input'});
  const prompt=event('UserPromptSubmit',4,{prompt:'sensitive expanded text'});
  const pre=event('PreToolUse',5,{tool_name:'Read',tool_use_id:'private-call',tool_input:{path:'secret'}});
  const post=event('PostToolUse',6,{tool_name:'Read',tool_use_id:'private-call',tool_response:'private response'});
  const stop=event('Stop',7,{last_assistant_message:'exact result',stop_hook_active:false});
  const end=event('SessionEnd',8,{reason:'prompt_input_exit'});
  const events=[start,expansion,prompt,pre,post,stop,end];
  const final={closed_at_ms:200,installed_skill_sha256_after:p(4),output_file_sha256:sha('exact result'),operator_confirmed_session_closed:true};
  const review=(rows=events,f=final)=>c.review(plan,pin,rows,f);
  const tests=[
    ['exact single session',()=>{const r=review();assert(r.status==='consistent_retained_observations');assert(r.matching_project_command_expansions===1);assert(r.exact_output_bytes_match_observed_stop);assert(r.tool_call_counts.paired_success_signals===1);assert(!r.skill_invocation_verified&&!r.execution_authorized&&!r.business_outcome_verified);}],
    ['no raw private text',()=>{const s=JSON.stringify({plan,events,review:review()});for(const x of ['private-session','private-call','private/project','synthetic input','sensitive expanded text','private response','exact result','secret'])assert(!s.includes(x));}],
    ['output mismatch',()=>assert(review(events,{...final,output_file_sha256:p(0)}).observed_deviations.includes('retained_output_differs_from_stop_output'))],
    ['missing output',()=>assert(review(events,{...final,output_file_sha256:null}).coverage_gaps.includes('exact_output_file_unavailable'))],
    ['no output claim on missing stop',()=>assert(!review(events.filter(e=>e!==stop)).exact_output_bytes_match_observed_stop)],
    ['post-install mutation',()=>assert(review(events,{...final,installed_skill_sha256_after:p(0)}).observed_deviations.includes('post_session_skill_changed'))],
    ['missing installed file',()=>assert(review(events,{...final,installed_skill_sha256_after:null}).coverage_gaps.includes('post_session_skill_unavailable'))],
    ['missing fresh session',()=>assert(review(events.filter(e=>e!==start)).coverage_gaps.includes('fresh_session_start_not_established'))],
    ['missing end',()=>assert(review(events.filter(e=>e!==end)).coverage_gaps.includes('single_session_end_not_established'))],
    ['two sessions retained',()=>assert(review([...events,event('SessionStart',9,{session_id:'second-session',source:'startup'})]).distinct_observed_sessions===2)],
    ['different expansion',()=>assert(review([...events.filter(e=>e!==expansion),event('UserPromptExpansion',3,{command_name:'demo',command_source:'plugin',expansion_type:'slash_command',prompt:'/demo synthetic input'})]).matching_project_command_expansions===0)],
    ['different task args',()=>assert(review([...events.filter(e=>e!==expansion),event('UserPromptExpansion',3,{command_name:'demo',command_source:'projectSettings',expansion_type:'slash_command',prompt:'/demo other'})]).matching_project_command_expansions===0)],
    ['unmatched tool call',()=>assert(review(events.filter(e=>e!==post)).coverage_gaps.includes('tool_call_lifecycle_incomplete_or_duplicate'))],
    ['tool outside inventory',()=>assert(review([...events,event('PreToolUse',9,{tool_name:'Bash',tool_use_id:'other'})]).observed_deviations.includes('tool_outside_reviewed_inventory_observed'))],
    ['tool failure',()=>assert(review([...events.filter(e=>e!==post),event('PostToolUseFailure',6,{tool_name:'Read',tool_use_id:'private-call'})]).observed_deviations.includes('tool_failure_observed'))],
    ['shell expansion',()=>assert(review([...events,event('PreSkillShellCommand',9,{tool_name:'Bash',tool_use_id:'shell'})]).observed_deviations.includes('skill_shell_command_observed'))],
    ['delegation',()=>assert(review([...events,event('SubagentStart',9,{agent_id:'private-agent'})]).coverage_gaps.includes('delegated_agent_context_observed'))],
    ['bypass mode',()=>assert(review([...events.filter(e=>e!==prompt),event('UserPromptSubmit',4,{permission_mode:'bypassPermissions'})]).observed_deviations.includes('bypass_permissions_mode_observed'))],
    ['different project',()=>assert(review([...events.filter(e=>e!==prompt),event('UserPromptSubmit',4,{}, {resolved_cwd:'/other'})]).observed_deviations.includes('event_outside_reviewed_project'))],
    ['stop failure',()=>assert(review([...events,event('StopFailure',9)]).observed_deviations.includes('turn_failure_observed'))],
    ['duplicate event refused',()=>assert.throws(()=>review([...events,pre]))],
    ['tampered event refused',()=>assert.throws(()=>review([...events.filter(e=>e!==pre),{...pre,project_matches:false}]))],
    ['other plan refused',()=>{const other=prepare({capture_id:id(99)});assert.throws(()=>review([...events,event('SessionStart',10,{source:'startup'},{},other)]));}],
    ['unconfirmed close refused',()=>assert.throws(()=>review(events,{...final,operator_confirmed_session_closed:false}))],
    ['unconfirmed prepare refused',()=>assert.throws(()=>prepare({confirm_isolated:false}))],
    ['different task pin refused',()=>assert.throws(()=>prepare({task_sha256:p(0)}))],
    ['mismatched installation refused',()=>assert.throws(()=>prepare({installed_skill_sha256:p(0)}))],
    ['setup authority mutation refused even repinned',()=>{const r=setup({execution_authorized:true});assert.throws(()=>prepare({setup:r,setup_pin:r.receipt_sha256}));}],
    ['removed skill refused',()=>{const r=setup({operation:'remove',skill_present_after_operation:false});assert.throws(()=>prepare({setup:r,setup_pin:r.receipt_sha256}));}],
    ['unrelated task refused',()=>assert.throws(()=>prepare({task_text:'/other input',task_sha256:sha('/other input')}))],
    ['duplicate reviewed tool refused',()=>assert.throws(()=>prepare({reviewed_tool_names:['Read','Read']}))],
    ['empty inventory remains incomplete',()=>assert(review([]).status==='incomplete_observation')],
    ['inventory deterministic',()=>assert(review().review_sha256===review(events.slice().reverse()).review_sha256)],
    ['future event refused',()=>assert.throws(()=>review(events,{...final,closed_at_ms:105}))],
    ['lone high surrogate not hashed',()=>assert(event('Stop',7,{last_assistant_message:String.fromCharCode(0xd800)}).detail.output_sha256===null)],
    ['lone low surrogate not hashed',()=>assert(event('Stop',7,{last_assistant_message:String.fromCharCode(0xdc00)}).detail.output_sha256===null)],
    ['valid surrogate pair hashed',()=>assert(event('Stop',7,{last_assistant_message:String.fromCodePoint(0x1f642)}).detail.output_sha256===sha(String.fromCodePoint(0x1f642)))],
    ['unknown permission mode',()=>assert(review([...events.filter(e=>e!==prompt),event('UserPromptSubmit',4,{permission_mode:'new-mode'})]).coverage_gaps.includes('permission_mode_not_observed'))],
    ['missing tool ID',()=>assert(review([...events,event('PreToolUse',9,{tool_name:'Read'})]).coverage_gaps.includes('tool_call_linkage_missing'))],
    ['multiple prompts',()=>assert(review([...events,event('UserPromptSubmit',9,{prompt:'extra'})]).coverage_gaps.includes('multiple_prompt_submissions'))],
    ['clock reversal',()=>assert(review([...events.filter(e=>e!==stop),event('Stop',7,{last_assistant_message:'exact result'},{observed_at_ms:102})]).observed_deviations.includes('inconsistent_session_boundaries'))]
  ];
  for(const [name,fn] of tests){try{fn();}catch(e){throw Error(name+': '+e.message);}}
  return tests.length;
}
test('native client exact observation contract and negative cases',()=>{
 const n=contractTests(createObserver,text=>createHash('sha256').update(text,'utf8').digest('hex'),assert);
 assert.equal(n,41);
});
