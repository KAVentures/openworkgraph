/* Pure exact native client observation contract. Host supplies real SHA-256. */
export function createObserver(sha) {
  const PLAN='openworkgraph.native-client-observation-plan.v1';
  const EVENT='openworkgraph.native-client-observation-event.v1';
  const REVIEW='openworkgraph.native-client-observation-review.v1';
  const SETUP='openworkgraph.native-skill-project-receipt.v1';
  const TYPES=Object.freeze(['SessionStart','UserPromptExpansion','UserPromptSubmit','PreToolUse','PostToolUse','PostToolUseFailure','PermissionRequest','PreSkillShellCommand','SubagentStart','SubagentStop','Stop','StopFailure','SessionEnd']);
  const TOOL_TYPES=new Set(['PreToolUse','PostToolUse','PostToolUseFailure','PermissionRequest','PreSkillShellCommand']);
  const MODES=['default','acceptEdits','plan','dontAsk','bypassPermissions','auto','delegate'];
  const SOURCES=['projectSettings','userSettings','policySettings','plugin','builtin','localSettings'];
  const START=['startup','resume','clear','compact'];
  const END=['clear','resume','logout','prompt_input_exit','other'];
  const MAX_EVENTS=2000;
  const HEX=/^[a-f0-9]{64}$/;
  const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
  const NAME=/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/;
  const TOOL=/^[A-Za-z0-9_.:/-]{1,160}$/;
  const VERSION=/^[A-Za-z0-9][A-Za-z0-9._+-]{0,79}$/;
  function need(ok,message){if(!ok)throw new Error(message);}
  function object(x){return x!==null&&typeof x==='object'&&!Array.isArray(x)&&[Object.prototype,null].includes(Object.getPrototypeOf(x));}
  function exact(x,keys,label){need(object(x)&&JSON.stringify(Object.keys(x).sort())===JSON.stringify(keys.slice().sort()),'Invalid '+label+' fields.');}
  function canonical(value){
    let n=0;
    function sort(v,depth){
      need(++n<=150000&&depth<=40,'Document complexity exceeded.');
      if(v===null||typeof v==='string'||typeof v==='boolean')return v;
      if(typeof v==='number'){need(Number.isSafeInteger(v),'Expected an exact integer.');return v;}
      if(Array.isArray(v))return v.map(x=>sort(x,depth+1));
      need(object(v),'Expected a JSON object.');
      const out=Object.create(null);
      for(const k of Object.keys(v).sort())out[k]=sort(v[k],depth+1);
      return out;
    }
    const result=JSON.stringify(sort(value,0));
    need(result.length<=16*1024*1024,'Document exceeds budget.');
    return result;
  }
  function pin(x){need(typeof x==='string'&&HEX.test(x),'Expected lowercase SHA-256.');return x;}
  function uuid(x){need(typeof x==='string'&&UUID.test(x),'Invalid local observation identifier.');return x;}
  function timestamp(x){need(Number.isSafeInteger(x)&&x>=0&&x<=8640000000000000,'Invalid timestamp.');return x;}
  function flag(x){need(typeof x==='boolean','Explicit boolean observation required.');return x;}
  function nullablePin(x){if(x!==null)pin(x);}
  function digest(v){return pin(sha(canonical(v)));}
  function seal(format,body,key){const row={format,...body};return {...row,[key]:digest(row)};}
  function verify(row,expected,format,key){
    pin(expected);need(object(row)&&row.format===format&&row[key]===expected,'Wrong observation artifact or independent pin.');
    need(digest(Object.fromEntries(Object.entries(row).filter(([k])=>k!==key)))===expected,'Observation artifact changed.');
  }
  function bounded(v,n){return typeof v==='string'&&v.length>0&&v.length<=n&&!/[\u0000-\u001f\u007f]/.test(v);}
  function validUnicode(v){
    for(let i=0;i<v.length;i++){
      const n=v.charCodeAt(i);
      if(n>=0xd800&&n<=0xdbff){
        const next=v.charCodeAt(++i);
        if(!(next>=0xdc00&&next<=0xdfff))return false;
      }else if(n>=0xdc00&&n<=0xdfff)return false;
    }
    return true;
  }
  function textPin(v){return typeof v==='string'&&v.length<=2*1024*1024&&validUnicode(v)?pin(sha(v)):null;}
  function tag(id,domain,v){return digest([id,domain,v]);}
  function classify(v,values){return values.includes(v)?v:'unrecognized';}
  function checkClass(v,values){need([...values,'unrecognized'].includes(v),'Unexpected observation classification.');}
  const SETUP_FLAGS=['project_isolation_verified','client_discovery_verified','skill_invocation_verified','client_permissions_verified','deployment_verified','business_outcome_verified','execution_authorized'];
  function inspectSetup(r,expected){
    verify(r,expected,SETUP,'receipt_sha256');
    exact(r,['format','operation','package_sha256','packet_sha256','proposal_sha256','skill_relative_path','skill_sha256','exact_installed_file_checked','skill_present_after_operation',...SETUP_FLAGS,'receipt_sha256'],'setup receipt');
    for(const k of ['package_sha256','packet_sha256','proposal_sha256','skill_sha256'])pin(r[k]);
    need(['install','review'].includes(r.operation)&&r.exact_installed_file_checked===true&&r.skill_present_after_operation===true,'An installed reviewed shadow skill is required.');
    need(SETUP_FLAGS.every(k=>r[k]===false),'Unexpected setup authority.');
    const m=/^\.claude\/skills\/([a-z][a-z0-9-]{0,63})\/SKILL\.md$/.exec(r.skill_relative_path);
    need(m&&NAME.test(m[1])&&!m[1].includes('--'),'Invalid reviewed skill path.');
    return m[1];
  }
  const PLAN_FIELDS=['format','capture_id','client','declared_client_version','setup_receipt_sha256','setup_file_sha256','package_sha256','packet_sha256','proposal_sha256','skill_sha256','skill_name','project_tag_sha256','task_sha256','policy_record_sha256','reviewed_tool_tags','expected_hook_types','prepared_at_ms','execution_authorized','client_permissions_verified','provider_attestation_verified','plan_sha256'];
  function prepare(s){
    exact(s,['capture_id','declared_client_version','setup','setup_pin','setup_file_sha256','installed_skill_sha256','project_path','task_text','task_sha256','policy_record_sha256','reviewed_tool_names','prepared_at_ms','confirm_isolated'],'preparation');
    need(s.confirm_isolated===true,'Explicit isolated observation confirmation required.');
    const id=uuid(s.capture_id),name=inspectSetup(s.setup,s.setup_pin);
    need(pin(s.installed_skill_sha256)===s.setup.skill_sha256,'Installed skill differs from setup receipt.');
    need(bounded(s.project_path,4096)&&validUnicode(s.project_path),'Invalid local project path.');
    need(typeof s.declared_client_version==='string'&&VERSION.test(s.declared_client_version),'Declare a client version.');
    need(typeof s.task_text==='string'&&s.task_text.length<=32000&&!/[\u0000-\u001f\u007f]/.test(s.task_text)&&(s.task_text==='/'+name||s.task_text.startsWith('/'+name+' ')),'Use the exact one-line manual slash command.');
    need(textPin(s.task_text)===pin(s.task_sha256),'Exact command bytes differ.');
    need(Array.isArray(s.reviewed_tool_names)&&s.reviewed_tool_names.length<=100&&s.reviewed_tool_names.every(x=>typeof x==='string'&&TOOL.test(x))&&new Set(s.reviewed_tool_names).size===s.reviewed_tool_names.length,'Invalid reviewed tool inventory.');
    return seal(PLAN,{capture_id:id,client:'claude_code',declared_client_version:s.declared_client_version,
      setup_receipt_sha256:s.setup_pin,setup_file_sha256:pin(s.setup_file_sha256),package_sha256:s.setup.package_sha256,packet_sha256:s.setup.packet_sha256,proposal_sha256:s.setup.proposal_sha256,skill_sha256:s.setup.skill_sha256,skill_name:name,
      project_tag_sha256:tag(id,'project',s.project_path),task_sha256:s.task_sha256,policy_record_sha256:pin(s.policy_record_sha256),
      reviewed_tool_tags:s.reviewed_tool_names.map(x=>tag(id,'tool',x)).sort(),expected_hook_types:[...TYPES],prepared_at_ms:timestamp(s.prepared_at_ms),
      execution_authorized:false,client_permissions_verified:false,provider_attestation_verified:false},'plan_sha256');
  }
  function inspectPlan(p,expected){
    verify(p,expected,PLAN,'plan_sha256');exact(p,PLAN_FIELDS,'plan');uuid(p.capture_id);
    need(p.client==='claude_code'&&typeof p.declared_client_version==='string'&&VERSION.test(p.declared_client_version)&&typeof p.skill_name==='string'&&NAME.test(p.skill_name)&&!p.skill_name.includes('--'),'Invalid client or skill identity.');
    for(const k of PLAN_FIELDS.filter(k=>k.endsWith('_sha256')))pin(p[k]);
    need(Array.isArray(p.reviewed_tool_tags)&&p.reviewed_tool_tags.length<=100&&p.reviewed_tool_tags.every(x=>typeof x==='string'&&HEX.test(x))&&new Set(p.reviewed_tool_tags).size===p.reviewed_tool_tags.length&&canonical(p.reviewed_tool_tags)===canonical(p.reviewed_tool_tags.slice().sort()),'Invalid tool tags.');
    need(canonical(p.expected_hook_types)===canonical(TYPES),'Unexpected hook inventory.');
    timestamp(p.prepared_at_ms);need(p.execution_authorized===false&&p.client_permissions_verified===false&&p.provider_attestation_verified===false,'Unexpected plan authority.');
    return p;
  }
  function projectMatches(p,path){return bounded(path,4096)&&validUnicode(path)&&tag(p.capture_id,'project',path)===p.project_tag_sha256;}
  const EVENT_FIELDS=['format','plan_sha256','event_id','event_type','session_tag_sha256','observed_at_ms','project_matches','permission_mode','agent_context_present','payload_sha256','detail','event_sha256'];
  function record(p,pinValue,payload,m){
    inspectPlan(p,pinValue);exact(m,['event_id','observed_at_ms','resolved_cwd','payload_sha256'],'hook metadata');
    need(object(payload)&&TYPES.includes(payload.hook_event_name)&&bounded(payload.session_id,512)&&validUnicode(payload.session_id),'Invalid or unsupported hook payload.');
    const type=payload.hook_event_name;
    let detail={};
    if(type==='SessionStart')detail={source:classify(payload.source,START)};
    else if(type==='UserPromptExpansion')detail={direct_slash_command:payload.expansion_type==='slash_command',expected_command:payload.command_name===p.skill_name,command_source:classify(payload.command_source,SOURCES),prompt_sha256:textPin(payload.prompt)};
    else if(type==='UserPromptSubmit')detail={prompt_sha256:textPin(payload.prompt)};
    else if(TOOL_TYPES.has(type)){
      const name=typeof payload.tool_name==='string'&&TOOL.test(payload.tool_name)?payload.tool_name:null;
      const call=bounded(payload.tool_use_id,512)&&validUnicode(payload.tool_use_id)?payload.tool_use_id:null;
      detail={tool_tag_sha256:name===null?null:tag(p.capture_id,'tool',name),call_tag_sha256:call===null?null:tag(p.capture_id,'call',call)};
    }else if(type==='Stop')detail={output_sha256:textPin(payload.last_assistant_message),stop_hook_active:payload.stop_hook_active===true};
    else if(type==='SessionEnd')detail={reason:classify(payload.reason,END)};
    const row=seal(EVENT,{plan_sha256:pinValue,event_id:uuid(m.event_id),event_type:type,session_tag_sha256:tag(p.capture_id,'session',payload.session_id),
      observed_at_ms:timestamp(m.observed_at_ms),project_matches:projectMatches(p,m.resolved_cwd),permission_mode:classify(payload.permission_mode,MODES),
      agent_context_present:typeof payload.agent_id==='string'&&payload.agent_id.length>0,payload_sha256:pin(m.payload_sha256),detail},'event_sha256');
    return inspectEvent(p,pinValue,row);
  }
  function inspectEvent(p,pinValue,e){
    verify(e,e?.event_sha256,EVENT,'event_sha256');exact(e,EVENT_FIELDS,'event');
    need(e.plan_sha256===pinValue,'Event belongs to another plan.');uuid(e.event_id);need(TYPES.includes(e.event_type),'Unknown hook event.');
    timestamp(e.observed_at_ms);need(e.observed_at_ms>=p.prepared_at_ms,'Event predates observation plan.');
    pin(e.session_tag_sha256);pin(e.payload_sha256);flag(e.project_matches);flag(e.agent_context_present);checkClass(e.permission_mode,MODES);
    const d=e.detail,t=e.event_type;
    if(t==='SessionStart'){exact(d,['source'],'session start');checkClass(d.source,START);}
    else if(t==='UserPromptExpansion'){exact(d,['direct_slash_command','expected_command','command_source','prompt_sha256'],'command expansion');flag(d.direct_slash_command);flag(d.expected_command);checkClass(d.command_source,SOURCES);nullablePin(d.prompt_sha256);}
    else if(t==='UserPromptSubmit'){exact(d,['prompt_sha256'],'prompt submission');nullablePin(d.prompt_sha256);}
    else if(TOOL_TYPES.has(t)){exact(d,['tool_tag_sha256','call_tag_sha256'],'tool observation');nullablePin(d.tool_tag_sha256);nullablePin(d.call_tag_sha256);}
    else if(t==='Stop'){exact(d,['output_sha256','stop_hook_active'],'turn stop');nullablePin(d.output_sha256);flag(d.stop_hook_active);}
    else if(t==='SessionEnd'){exact(d,['reason'],'session end');checkClass(d.reason,END);}
    else exact(d,[],'boundary observation');
    return e;
  }
  function review(p,pinValue,events,final){
    inspectPlan(p,pinValue);
    exact(final,['closed_at_ms','installed_skill_sha256_after','output_file_sha256','operator_confirmed_session_closed'],'final observation');
    need(final.operator_confirmed_session_closed===true,'Explicit closed-session confirmation required.');timestamp(final.closed_at_ms);
    need(final.closed_at_ms>=p.prepared_at_ms,'Invalid finalization time.');nullablePin(final.installed_skill_sha256_after);nullablePin(final.output_file_sha256);
    need(Array.isArray(events)&&events.length<=MAX_EVENTS,'Observation event inventory exceeds budget.');
    const ordered=events.map(e=>inspectEvent(p,pinValue,e)).slice().sort((a,b)=>a.observed_at_ms-b.observed_at_ms||(a.event_id<b.event_id?-1:a.event_id>b.event_id?1:0));
    need(new Set(ordered.map(e=>e.event_id)).size===ordered.length,'Duplicate event ID.');
    need(ordered.every(e=>e.observed_at_ms<=final.closed_at_ms),'Event follows finalization.');
    const counts=Object.fromEntries(TYPES.map(t=>[t,ordered.filter(e=>e.event_type===t).length]));
    const all=t=>ordered.filter(e=>e.event_type===t);
    const gaps=new Set(),deviations=new Set(),gap=x=>gaps.add(x),dev=x=>deviations.add(x);
    const sessions=new Set(ordered.map(e=>e.session_tag_sha256));
    if(sessions.size!==1)gap('not_exactly_one_observed_session');
    if(ordered.some(e=>!e.project_matches))dev('event_outside_reviewed_project');
    if(ordered.some(e=>e.permission_mode==='bypassPermissions'))dev('bypass_permissions_mode_observed');
    if(ordered.some(e=>e.permission_mode==='unrecognized'))gap('permission_mode_not_observed');
    if(ordered.some(e=>e.agent_context_present)||counts.SubagentStart||counts.SubagentStop)gap('delegated_agent_context_observed');
    const starts=all('SessionStart'),ends=all('SessionEnd'),expansions=all('UserPromptExpansion'),stops=all('Stop');
    const matches=expansions.filter(e=>e.detail.direct_slash_command&&e.detail.expected_command&&e.detail.command_source==='projectSettings'&&e.detail.prompt_sha256===p.task_sha256&&e.project_matches);
    if(starts.length!==1||starts[0].detail.source!=='startup')gap('fresh_session_start_not_established');
    if(ends.length!==1)gap('single_session_end_not_established');
    if(ends.some(e=>['clear','resume','logout','unrecognized'].includes(e.detail.reason)))gap('session_end_reason_requires_review');
    if(expansions.length!==1||matches.length!==1)gap('single_exact_project_command_expansion_not_established');
    if(expansions.some(e=>!matches.includes(e)))dev('different_or_unresolved_command_expansion');
    if(counts.UserPromptSubmit>1)gap('multiple_prompt_submissions');
    if(counts.Stop!==1)gap('single_turn_stop_not_established');
    if(stops.some(e=>e.detail.stop_hook_active))gap('stop_hook_continuation_observed');
    if(counts.StopFailure)dev('turn_failure_observed');
    if(counts.PreSkillShellCommand)dev('skill_shell_command_observed');
    if(final.installed_skill_sha256_after===null)gap('post_session_skill_unavailable');
    else if(final.installed_skill_sha256_after!==p.skill_sha256)dev('post_session_skill_changed');
    if(final.output_file_sha256===null)gap('exact_output_file_unavailable');
    if(stops.length===1){
      if(stops[0].detail.output_sha256===null)gap('stop_output_not_observed');
      else if(final.output_file_sha256!==null&&stops[0].detail.output_sha256!==final.output_file_sha256)dev('retained_output_differs_from_stop_output');
    }
    if(starts.length===1&&ends.length===1&&matches.length===1&&stops.length===1){
      const bounds=[starts[0],matches[0],stops[0],ends[0]];
      if(bounds.some((e,i)=>i>0&&e.observed_at_ms<bounds[i-1].observed_at_ms))dev('inconsistent_session_boundaries');
      else if(bounds.some((e,i)=>i>0&&e.observed_at_ms===bounds[i-1].observed_at_ms))gap('boundary_order_at_clock_resolution_unknown');
      if(ordered.some(e=>e.observed_at_ms<starts[0].observed_at_ms||e.observed_at_ms>ends[0].observed_at_ms))dev('event_outside_observed_session_boundaries');
      if(ordered.some(e=>TOOL_TYPES.has(e.event_type)&&(e.observed_at_ms<matches[0].observed_at_ms||e.observed_at_ms>stops[0].observed_at_ms)))gap('tool_activity_outside_selected_turn');
    }
    const allowed=new Set(p.reviewed_tool_tags),calls=new Map();
    for(const e of ordered.filter(e=>TOOL_TYPES.has(e.event_type))){
      const {tool_tag_sha256:tool,call_tag_sha256:call}=e.detail;
      if(tool===null)gap('tool_identity_missing');else if(!allowed.has(tool))dev('tool_outside_reviewed_inventory_observed');
      if(e.event_type==='PreSkillShellCommand')continue;
      if(call===null){gap('tool_call_linkage_missing');continue;}
      const key=e.session_tag_sha256+':'+call;
      if(!calls.has(key))calls.set(key,{pre:[],post:[],failure:[],permission:[],tools:new Set()});
      const row=calls.get(key);if(tool!==null)row.tools.add(tool);
      if(e.event_type==='PreToolUse')row.pre.push(e);
      if(e.event_type==='PostToolUse')row.post.push(e);
      if(e.event_type==='PostToolUseFailure')row.failure.push(e);
      if(e.event_type==='PermissionRequest')row.permission.push(e);
    }
    let paired=0,failed=0,unresolved=0;
    for(const row of calls.values()){
      if(row.failure.length){failed++;dev('tool_failure_observed');}
      if(row.tools.size!==1){gap('tool_call_identity_inconsistent');unresolved++;continue;}
      if(row.pre.length!==1||row.post.length+row.failure.length!==1){gap('tool_call_lifecycle_incomplete_or_duplicate');unresolved++;continue;}
      const result=row.post[0]||row.failure[0];
      if(result.observed_at_ms<row.pre[0].observed_at_ms){dev('tool_result_precedes_request');unresolved++;continue;}
      if(row.post.length===1)paired++;
    }
    return seal(REVIEW,{plan_sha256:pinValue,package_sha256:p.package_sha256,skill_sha256:p.skill_sha256,setup_receipt_sha256:p.setup_receipt_sha256,setup_file_sha256:p.setup_file_sha256,task_sha256:p.task_sha256,policy_record_sha256:p.policy_record_sha256,
      final:{...final},event_count:ordered.length,event_counts:counts,event_inventory_sha256:digest(ordered.map(e=>[e.event_id,e.event_sha256])),
      event_inventory:ordered.map(e=>({event_id:e.event_id,event_sha256:e.event_sha256})),distinct_observed_sessions:sessions.size,matching_project_command_expansions:matches.length,
      tool_call_counts:{linked_calls:calls.size,paired_success_signals:paired,failure_signals:failed,unresolved_calls:unresolved},
      coverage_gaps:[...gaps].sort(),observed_deviations:[...deviations].sort(),
      status:deviations.size?'observed_deviations':gaps.size?'incomplete_observation':'consistent_retained_observations',
      exact_output_bytes_match_observed_stop:stops.length===1&&final.output_file_sha256!==null&&final.output_file_sha256===stops[0].detail.output_sha256,
      hook_payload_origin_verified:false,provider_attestation_verified:false,complete_hook_observation_verified:false,actual_skill_loaded_verified:false,skill_invocation_verified:false,client_permissions_verified:false,business_outcome_verified:false,deployment_verified:false,execution_authorized:false},'review_sha256');
  }
  return {TYPES,MAX_EVENTS,canonical,digest,pin,inspectSetup,prepare,inspectPlan,projectMatches,record,inspectEvent,review};
}
