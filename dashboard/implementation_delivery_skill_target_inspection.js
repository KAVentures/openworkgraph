/* Read-only company-managed target inspection. The approved external
 * decision and the reviewed shadow artifact remain distinct from runtime
 * permissions, effective configuration and business execution.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as P from './implementation_delivery_skill_portfolio.js';
import * as R from './implementation_delivery_skill_release_review.js';

export const REQUEST='openworkgraph.native-skill-target-inspection-request.v1';
export const BINDING='openworkgraph.native-skill-private-target-binding.v1';
export const CAPTURE='openworkgraph.native-skill-target-inspection-capture.v1';
export const REVIEW='openworkgraph.native-skill-target-inspection-review.v1';
export const CHECKPOINT='openworkgraph.native-skill-target-inspection-checkpoint.v1';
export const CONFIG_SLOTS=Object.freeze([
  {slot:'project_settings',relative_path:'.claude/settings.json'},
  {slot:'project_local_settings',relative_path:'.claude/settings.local.json'},
  {slot:'project_mcp',relative_path:'.mcp.json'},
  {slot:'project_instructions',relative_path:'CLAUDE.md'},
  {slot:'project_claude_instructions',relative_path:'.claude/CLAUDE.md'},
  {slot:'project_local_instructions',relative_path:'CLAUDE.local.md'}
]);
export const FILE_STATES=Object.freeze(['present','absent','unreadable_or_unsafe']);
export const DIRECTORY_STATES=Object.freeze(['exact_only','absent','unexpected_members','unreadable_or_unsafe']);
export const MATCH_STATES=Object.freeze(['matches_expected','missing_expected','unexpected_present','different_bytes','unreadable_or_unsafe']);
export const MAX_READ_BYTES=8*1024*1024,MAX_CAPTURES=200;
const MAX_DOCUMENT_BYTES=8*1024*1024-1,enc=new TextEncoder();
const FLAGS=['execution_authorized','deployment_verified','production_approval_granted','effective_client_configuration_verified',
  'client_permissions_verified','client_discovery_verified','skill_invocation_verified','business_outcome_verified',
  'actual_target_identity_verified','operator_identity_verified','source_authenticity_verified','external_sharing_authorized',
  'chronology_independently_verified','production_artifact_semantics_verified'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const sort=(rows,key)=>rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);
const copy=x=>JSON.parse(canonical(x));
const time=(v,min=0)=>integer(v,min,P.MAX_MINUTE,'declared UTC minute');
function budget(v){need(enc.encode(canonical(v)).byteLength<=MAX_DOCUMENT_BYTES,'Target inspection artifact exceeds local document budget.');}
function name(v){need(typeof v==='string'&&/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(v)&&!v.includes('--'),'Invalid selected skill name.');}
function checkFlags(v){need(FLAGS.every(k=>v[k]===false),'Target inspection asserts unsupported authority.');}
function checkedExpected(r){
  exact(r,['slot','expected_sha256','expected_bytes'],'selected target configuration expectation');
  need(CONFIG_SLOTS.some(s=>s.slot===r.slot),'Unknown explicitly reviewed local configuration slot.');
  if(r.expected_sha256===null)need(r.expected_bytes===null,'Expected absence must not claim bytes.');
  else{pin(r.expected_sha256);integer(r.expected_bytes,0,MAX_READ_BYTES,'expected configuration file bytes');}
  return r;
}
function validateConfig(rows){
  need(Array.isArray(rows)&&rows.length===CONFIG_SLOTS.length,'Explicitly review every selected project-local configuration slot.');
  index(rows,r=>r.slot,'selected configuration slot');for(const r of rows)checkedExpected(r);
  need(equal(rows,sort(rows,r=>r.slot)),'Configuration expectation order differs.');return rows;
}
function expectationRows(request){
  return [{slot:'skill',relative_path:'.claude/skills/'+request.skill_name+'/SKILL.md',expected_sha256:request.desired_skill_sha256,expected_bytes:null},
    ...request.configuration_expectations.map(r=>({...r,relative_path:CONFIG_SLOTS.find(s=>s.slot===r.slot).relative_path}))];
}
export function selectedTargetPaths(request){name(request.skill_name);return expectationRows(request).map(r=>({slot:r.slot,relative_path:r.relative_path}));}
async function requestFromVerified(scopePin,ledger,ledgerPin,report,reportPin,policyPin,h,hPin,release,releasePin,spec){
  exact(spec,['project_id','skill_name','target_id','target_binding_sha256','target_mapping_review_sha256','configuration_review_sha256',
    'coordinator_id','declared_issued_minute','maximum_capture_age_minutes','configuration_expectations'],'selected target inspection declaration');
  ident(spec.project_id,'opaque original project');name(spec.skill_name);ident(spec.target_id,'opaque target ID');ident(spec.coordinator_id,'opaque target coordinator');
  for(const k of ['target_binding_sha256','target_mapping_review_sha256','configuration_review_sha256'])pin(spec[k],k);
  time(spec.declared_issued_minute,release.declared_review_minute);
  integer(spec.maximum_capture_age_minutes,1,525600,'maximum declared capture age');
  validateConfig(spec.configuration_expectations);
  const r=release.rows.find(x=>x.project_id===spec.project_id&&x.skill_name===spec.skill_name);
  need(r?.release_state==='declared_release_current'&&spec.declared_issued_minute<r.declared_valid_until_minute,
    'Select an exact current external release record with remaining declared validity.');
  const e=h.events.find(x=>x.returned.decision_sha256===r.latest_decision_sha256);
  need(e&&e.returned.assignment_sha256===r.current_assignment_sha256,'Original company decision missing.');
  const d=e.returned.dossier,v=e.returned.decision;
  need(spec.target_id!==spec.project_id,'Use a distinct opaque target ID, not the original shadow project label.');
  const result=await seal(REQUEST,{scope_sha256:scopePin,portfolio_ledger_sha256:ledgerPin,portfolio_ledger_event_count:ledger.events.length,
    portfolio_report_sha256:reportPin,release_history_sha256:hPin,release_history_event_count:h.events.length,
    release_policy_version_count:h.policy_versions.length,release_status_sha256:releasePin,release_review_minute:release.declared_review_minute,
    company_policy_sha256:policyPin,assignment_sha256:d.assignment_sha256,dossier_sha256:d.dossier_sha256,decision_sha256:v.decision_sha256,
    external_decision_record_sha256:v.external_decision_record_sha256,declared_release_valid_until_minute:v.declared_valid_until_minute,
    desired_package_sha256:d.desired_package_sha256,desired_skill_sha256:d.desired_skill_sha256,original_shadow_artifact_only:true,
    target_client:'claude_code',...copy(spec),local_read_only_requested:true,includes_original_private_instructions:false,
    user_and_managed_settings_not_covered:true,declared_time_only:true,...flags()},'request_sha256');
  await inspectTargetRequest(result,result.request_sha256);return result;
}
export async function makeTargetRequest(basis,spec,confirmed){
  need(confirmed===true,'Explicit company-managed target read-only inspection required.');
  const {scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,history,historyPin,release,releasePin}=basis;
  await R.verifyReleaseStatus(release,releasePin,scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,history,historyPin);
  return requestFromVerified(scopePin,ledger,ledgerPin,report,reportPin,policyPin,history,historyPin,release,releasePin,spec);
}
/* Reconstruct a bounded batch of target requests against one exact release
 * basis. The individual request contract remains the sole projection.
 */
export async function verifyTargetRequestsAtBasis(basis,entries){
  const {scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,history,historyPin,release,releasePin}=basis;
  await R.verifyReleaseStatus(release,releasePin,scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,history,historyPin);
  need(Array.isArray(entries)&&entries.length<=100,'Invalid bounded target request population.');
  for(const e of entries){
    exact(e,['request','request_sha256'],'original independently pinned target request');
    const v=e.request;await inspectTargetRequest(v,e.request_sha256);
    const spec=Object.fromEntries(['project_id','skill_name','target_id','target_binding_sha256','target_mapping_review_sha256','configuration_review_sha256',
      'coordinator_id','declared_issued_minute','maximum_capture_age_minutes','configuration_expectations'].map(k=>[k,v[k]]));
    const rebuilt=await requestFromVerified(scopePin,ledger,ledgerPin,report,reportPin,policyPin,history,historyPin,release,releasePin,spec);
    need(equal(v,rebuilt),'Target request differs from the original frozen release basis.');
  }
  return entries;
}
export async function inspectTargetRequest(v,expected){
  budget(v);await verify(v,expected,REQUEST,'request_sha256');checkFlags(v);
  exact(v,['format','scope_sha256','portfolio_ledger_sha256','portfolio_ledger_event_count','portfolio_report_sha256','release_history_sha256',
    'release_history_event_count','release_policy_version_count','release_status_sha256','release_review_minute','company_policy_sha256',
    'assignment_sha256','dossier_sha256','decision_sha256','external_decision_record_sha256','declared_release_valid_until_minute',
    'desired_package_sha256','desired_skill_sha256','original_shadow_artifact_only','target_client','project_id','skill_name','target_id',
    'target_binding_sha256','target_mapping_review_sha256','configuration_review_sha256','coordinator_id','declared_issued_minute',
    'maximum_capture_age_minutes','configuration_expectations','local_read_only_requested','includes_original_private_instructions',
    'user_and_managed_settings_not_covered','declared_time_only',...FLAGS,'request_sha256'],'selected target inspection request');
  for(const k of ['scope_sha256','portfolio_ledger_sha256','portfolio_report_sha256','release_history_sha256','release_status_sha256',
    'company_policy_sha256','assignment_sha256','dossier_sha256','decision_sha256','external_decision_record_sha256','desired_package_sha256',
    'desired_skill_sha256','target_binding_sha256','target_mapping_review_sha256','configuration_review_sha256'])pin(v[k],k);
  integer(v.portfolio_ledger_event_count,1,P.MAX_RETURNS,'portfolio prefix length');integer(v.release_history_event_count,1,R.MAX_HISTORY,'release history prefix length');
  integer(v.release_policy_version_count,1,50,'release policy version prefix length');
  time(v.release_review_minute);time(v.declared_issued_minute,v.release_review_minute);time(v.declared_release_valid_until_minute,v.declared_issued_minute+1);
  integer(v.maximum_capture_age_minutes,1,525600,'maximum declared capture age');
  ident(v.project_id,'opaque original project');name(v.skill_name);ident(v.target_id,'opaque target ID');ident(v.coordinator_id,'opaque target coordinator');
  need(v.project_id!==v.target_id,'Original shadow project and target labels must differ.');
  validateConfig(v.configuration_expectations);
  need(v.target_client==='claude_code'&&v.original_shadow_artifact_only===true&&v.local_read_only_requested===true&&
    v.includes_original_private_instructions===false&&v.user_and_managed_settings_not_covered===true&&v.declared_time_only===true,'Unexpected target inspection scope.');
  return v;
}
/* Reconstruct the historical request even after later project or release
 * returns extend their original histories. No self-resealed current status
 * can replace the original independently retained request basis. */
export async function verifyTargetRequest(basis,v,expected){
  await inspectTargetRequest(v,expected);
  const {scope,scopePin,ledger,ledgerPin,policy,policyPin,history,historyPin}=basis;
  await R.inspectReleaseHistory(scope,scopePin,ledger,ledgerPin,policy,policyPin,history,historyPin);
  need(v.scope_sha256===scopePin&&v.portfolio_ledger_event_count<=ledger.events.length&&v.release_history_event_count<=history.events.length&&
    v.release_policy_version_count<=history.policy_versions.length,'Target request is outside retained original history.');
  const l=await P.makePortfolioLedger(scope,scopePin,ledger.events.slice(0,v.portfolio_ledger_event_count),true);
  need(l.ledger_sha256===v.portfolio_ledger_sha256,'Target request historical portfolio prefix differs.');
  const r=await P.makePortfolioReport(scope,scopePin,l,l.ledger_sha256,v.release_review_minute,true);
  need(r.report_sha256===v.portfolio_report_sha256,'Target request historical portfolio report differs.');
  const versions=history.policy_versions.slice(0,v.release_policy_version_count),p=versions.at(-1);
  need(p.policy_sha256===v.company_policy_sha256,'Target request historical policy differs.');
  const h=await R.makeReleaseHistory(scope,scopePin,l,l.ledger_sha256,p.policy,p.policy_sha256,history.events.slice(0,v.release_history_event_count),true,versions);
  need(h.history_sha256===v.release_history_sha256,'Target request historical release history differs.');
  const release=await R.makeReleaseStatus(scope,scopePin,l,l.ledger_sha256,r,r.report_sha256,p.policy,p.policy_sha256,h,h.history_sha256,true);
  need(release.report_sha256===v.release_status_sha256,'Target request historical release status differs.');
  const spec=Object.fromEntries(['project_id','skill_name','target_id','target_binding_sha256','target_mapping_review_sha256','configuration_review_sha256',
    'coordinator_id','declared_issued_minute','maximum_capture_age_minutes','configuration_expectations'].map(k=>[k,v[k]]));
  const rebuilt=await requestFromVerified(scopePin,l,l.ledger_sha256,r,r.report_sha256,p.policy_sha256,h,h.history_sha256,release,release.report_sha256,spec);
  need(equal(v,rebuilt),'Target request differs from original historical release basis.');return v;
}
/* Private binding has a random nonce; it never includes a local path.
 * The collector computes a salted root tag from path + directory identity.
 * The browser receives only the binding digest, not the private binding. */
export async function makeTargetBinding(spec,confirmed){
  need(confirmed===true,'Explicit local target binding required.');
  exact(spec,['target_id','nonce','root_tag_sha256'],'private local target binding declaration');
  ident(spec.target_id,'opaque target ID');pin(spec.nonce,'private random target nonce');pin(spec.root_tag_sha256);
  return seal(BINDING,{...copy(spec),private_binding_only:true,root_path_included:false,actual_target_identity_verified:false},'binding_sha256');
}
export async function inspectTargetBinding(v,expected){
  budget(v);await verify(v,expected,BINDING,'binding_sha256');
  need(equal(v,await makeTargetBinding({target_id:v.target_id,nonce:v.nonce,root_tag_sha256:v.root_tag_sha256},true)),'Private target binding differs.');return v;
}
function checkedObserved(row,expectation){
  exact(row,['slot','file_state','observed_sha256','observed_bytes'],'selected local file observation');
  need(row.slot===expectation.slot&&FILE_STATES.includes(row.file_state),'Unexpected local file observation slot or status.');
  if(row.file_state==='present'){pin(row.observed_sha256);integer(row.observed_bytes,0,MAX_READ_BYTES,'observed file bytes');}
  else need(row.observed_sha256===null&&row.observed_bytes===null,'Unavailable file must not claim observed bytes.');
  const match=row.file_state==='unreadable_or_unsafe'?'unreadable_or_unsafe':
    expectation.expected_sha256===null?(row.file_state==='absent'?'matches_expected':'unexpected_present'):
      row.file_state==='absent'?'missing_expected':row.observed_sha256===expectation.expected_sha256&&
        (expectation.expected_bytes===null||row.observed_bytes===expectation.expected_bytes)?'matches_expected':'different_bytes';
  return {...copy(row),match_state:match};
}
export async function makeTargetCapture(request,requestPin,spec,confirmed){
  need(confirmed===true,'Explicit selected read-only target file observation required.');
  await inspectTargetRequest(request,requestPin);
  exact(spec,['operator_id','run_id','declared_capture_started_minute','declared_capture_finished_minute','skill_directory_state','observations'],
    'selected target file observation declaration');
  ident(spec.operator_id,'opaque local operator');need(typeof spec.run_id==='string'&&/^[a-f0-9]{32}$/.test(spec.run_id),'Invalid distinct capture run ID.');
  time(spec.declared_capture_started_minute,request.declared_issued_minute);time(spec.declared_capture_finished_minute,spec.declared_capture_started_minute);
  need(DIRECTORY_STATES.includes(spec.skill_directory_state),'Invalid local skill directory observation.');
  const expected=expectationRows(request);
  need(Array.isArray(spec.observations)&&spec.observations.length===expected.length,'Incomplete selected file observation inventory.');
  const by=index(spec.observations,r=>r.slot,'selected observed file'),rows=expected.map(r=>checkedObserved(by.get(r.slot),r));
  const skill=rows.find(r=>r.slot==='skill');
  if(spec.skill_directory_state==='absent')need(skill.file_state==='absent','Absent selected skill directory cannot contain an observed file.');
  if(spec.skill_directory_state==='exact_only')need(skill.file_state!=='absent','Observed exact-only directory lacks its declared skill file.');
  const result=await seal(CAPTURE,{request_sha256:requestPin,scope_sha256:request.scope_sha256,assignment_sha256:request.assignment_sha256,
    decision_sha256:request.decision_sha256,company_policy_sha256:request.company_policy_sha256,target_id:request.target_id,
    target_binding_sha256:request.target_binding_sha256,project_id:request.project_id,skill_name:request.skill_name,
    desired_package_sha256:request.desired_package_sha256,desired_skill_sha256:request.desired_skill_sha256,
    operator_id:spec.operator_id,run_id:spec.run_id,declared_capture_started_minute:spec.declared_capture_started_minute,
    declared_capture_finished_minute:spec.declared_capture_finished_minute,skill_directory_state:spec.skill_directory_state,rows,
    all_selected_file_expectations_match:rows.every(r=>r.match_state==='matches_expected')&&spec.skill_directory_state==='exact_only',
    capture_within_original_declared_release_window:spec.declared_capture_finished_minute<request.declared_release_valid_until_minute,
    local_read_only_declared:true,original_file_contents_included:false,private_target_binding_included:false,
    local_path_included:false,atomic_snapshot_verified:false,declared_time_only:true,...flags()},'capture_sha256');
  budget(result);return result;
}
export async function inspectTargetCapture(request,requestPin,v,expected){
  budget(v);await verify(v,expected,CAPTURE,'capture_sha256');
  const spec={...Object.fromEntries(['operator_id','run_id','declared_capture_started_minute','declared_capture_finished_minute','skill_directory_state'].map(k=>[k,v[k]])),
    observations:v.rows.map(r=>Object.fromEntries(['slot','file_state','observed_sha256','observed_bytes'].map(k=>[k,r[k]])))};
  need(equal(v,await makeTargetCapture(request,requestPin,spec,true)),'Exact target capture differs from reviewed local file expectation.');return v;
}
/* Exact local resume artifact; no binding secret or file contents. */
async function checkedCaptures(request,requestPin,captures){
  need(Array.isArray(captures)&&captures.length<=MAX_CAPTURES,'Invalid bounded target capture population.');
  const ids=new Set(),pins=new Set(),out=[];let prior=null;
  for(const c of captures){
    exact(c,['capture','capture_sha256'],'original independently pinned target capture');
    const v=await inspectTargetCapture(request,requestPin,c.capture,c.capture_sha256);
    need(!ids.has(v.run_id)&&!pins.has(c.capture_sha256),'Duplicate target capture run or digest.');
    ids.add(v.run_id);pins.add(c.capture_sha256);
    if(prior)need(v.declared_capture_started_minute>=prior.declared_capture_finished_minute,'Overlapping or reversed declared target capture windows.');
    out.push(v);prior=v;
  }
  return out;
}
export async function makeTargetCheckpoint(request,requestPin,captures,confirmed){
  need(confirmed===true,'Explicit selected target checkpoint retention required.');
  await inspectTargetRequest(request,requestPin);budget(captures);await checkedCaptures(request,requestPin,captures);
  const result=await seal(CHECKPOINT,{scope_sha256:request.scope_sha256,request:copy(request),request_sha256:requestPin,
    target_id:request.target_id,captures:copy(captures),capture_count:captures.length,
    original_private_target_binding_included:false,original_file_contents_included:false,contains_sensitive_opaque_references:true,
    declared_time_only:true,...flags()},'checkpoint_sha256');
  budget(result);return result;
}
export async function inspectTargetCheckpoint(v,expected){
  budget(v);await verify(v,expected,CHECKPOINT,'checkpoint_sha256');
  need(equal(v,await makeTargetCheckpoint(v.request,v.request_sha256,v.captures,true)),'Exact target checkpoint differs.');
  return v;
}
export function extendsTargetCheckpoint(old,next){
  return old.request_sha256===next.request_sha256&&old.captures.length<=next.captures.length&&
    old.captures.every((c,i)=>equal(c,next.captures[i]));
}
function comparison(a,b){
  const before=index(a.rows,r=>r.slot,'previous target observation');
  return b.rows.filter(r=>!equal(r,before.get(r.slot))).map(r=>({slot:r.slot,previous_match_state:before.get(r.slot).match_state,
    current_match_state:r.match_state,observed_file_state_changed:before.get(r.slot).file_state!==r.file_state,
    observed_digest_changed:before.get(r.slot).observed_sha256!==r.observed_sha256}));
}
export async function makeTargetReview(basis,request,requestPin,captures,confirmed){
  need(confirmed===true,'Explicit complete selected target inspection review required.');
  await verifyTargetRequest(basis,request,requestPin);
  const {scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,history,historyPin,release,releasePin}=basis;
  await R.verifyReleaseStatus(release,releasePin,scope,scopePin,ledger,ledgerPin,report,reportPin,policy,policyPin,history,historyPin);
  const checked=await checkedCaptures(request,requestPin,captures),rows=[];let prior=null;
  for(const v of checked){
    need(v.declared_capture_finished_minute<=release.declared_review_minute,'Current release review precedes retained target capture.');
    rows.push({capture_sha256:v.capture_sha256,run_id:v.run_id,operator_id:v.operator_id,declared_capture_started_minute:v.declared_capture_started_minute,
      declared_capture_finished_minute:v.declared_capture_finished_minute,skill_directory_state:v.skill_directory_state,
      all_selected_file_expectations_match:v.all_selected_file_expectations_match,
      capture_within_original_declared_release_window:v.capture_within_original_declared_release_window,
      observed_file_changes:prior?comparison(prior,v):[],selected_skill_directory_state_changed:prior?prior.skill_directory_state!==v.skill_directory_state:null});
    prior=v;
  }
  const current=release.rows.find(r=>r.project_id===request.project_id&&r.skill_name===request.skill_name);
  need(current,'Selected original assignment absent from current frozen scope.');
  const currentRelease=current.release_state==='declared_release_current'&&current.current_assignment_sha256===request.assignment_sha256&&
    current.latest_decision_sha256===request.decision_sha256&&current.latest_decision_policy_sha256===request.company_policy_sha256;
  const age=prior===null?null:release.declared_review_minute-prior.declared_capture_finished_minute;
  const fresh=age!==null&&age<=request.maximum_capture_age_minutes;
  const state=!currentRelease?'release_record_no_longer_current':prior===null?'awaiting_target_observation':
    !prior.all_selected_file_expectations_match?'selected_file_discrepancy':!fresh?'declared_capture_stale':
      !prior.capture_within_original_declared_release_window?'capture_outside_original_window':'selected_files_match_current_declared_expectation';
  const result=await seal(REVIEW,{request_sha256:requestPin,scope_sha256:scopePin,current_release_status_sha256:releasePin,
    current_company_policy_sha256:policyPin,current_release_history_sha256:historyPin,declared_review_minute:release.declared_review_minute,
    project_id:request.project_id,skill_name:request.skill_name,target_id:request.target_id,target_binding_sha256:request.target_binding_sha256,
    original_decision_sha256:request.decision_sha256,current_decision_sha256:current.latest_decision_sha256,
    current_release_state:current.release_state,original_release_record_current:currentRelease,target_review_state:state,
    capture_count:rows.length,latest_capture_sha256:prior?.capture_sha256??null,latest_capture_age_minutes:age,
    latest_capture_within_declared_age_limit:fresh,latest_selected_files_match:prior?.all_selected_file_expectations_match??null,
    latest_file_observations:prior?.rows??[],historical_discrepancy_capture_count:rows.filter(r=>!r.all_selected_file_expectations_match).length,
    rows,original_private_target_binding_included:false,original_file_contents_included:false,user_and_managed_settings_not_covered:true,
    original_shadow_artifact_only:true,declared_time_only:true,...flags()},'review_sha256');
  budget(result);return result;
}
export async function verifyTargetReview(basis,request,requestPin,captures,v,expected){
  budget(v);await verify(v,expected,REVIEW,'review_sha256');
  need(equal(v,await makeTargetReview(basis,request,requestPin,captures,true)),'Target inspection review differs from exact retained evidence.');return v;
}
