/* Purpose-limited company portfolio owner work packets and returned review
 * status. Actual ownership, work performed and business outcome are external.
 * A status return never changes an implementation review or approves a skill.
 */
import {canonical,digest,exact,ident,integer,pin,index,requireValue as need,seal,verify,equal} from './implementation_delivery_study.js';
import * as P from './implementation_delivery_skill_portfolio.js';
import * as D from './implementation_delivery_skill_shadow_decision.js';

export const PACKET='openworkgraph.native-skill-portfolio-owner-packet.v1';
export const RETURN='openworkgraph.native-skill-portfolio-owner-return.v1';
export const LEDGER='openworkgraph.native-skill-portfolio-owner-history.v1';
export const REPORT='openworkgraph.native-skill-portfolio-owner-followup.v1';
export const STATUSES=Object.freeze(['not_started','in_progress','blocked','review_submitted','declined']);
export const BLOCKERS=Object.freeze(['awaiting_original_evidence','awaiting_company_review','awaiting_project_owner','access_not_available',
  'requires_revised_skill','requires_additional_test','requires_independent_review','requires_source_check','other_reviewed_blocker']);
export const FOLLOWUP_STATES=Object.freeze(['no_owner_action','awaiting_owner_return',...STATUSES]);
export const MAX_PACKET_ACTIONS=100,MAX_RETURNS=400,MAX_EVIDENCE_PINS=20;
const MAX_BYTES=8*1024*1024-1,enc=new TextEncoder();
const FLAGS=['production_approval_granted','execution_authorized','deployment_verified','business_outcome_verified',
  'work_completion_verified','owner_identity_verified','owner_authority_verified','reviewer_identity_verified',
  'source_authenticity_verified','external_sharing_authorized','chronology_independently_verified',
  'automatic_task_creation_performed','implementation_review_changed'];
const flags=()=>Object.fromEntries(FLAGS.map(k=>[k,false]));
const key=r=>r.project_id+'|'+r.skill_name;
const sort=(rows,fn)=>rows.slice().sort((a,b)=>fn(a)<fn(b)?-1:fn(a)>fn(b)?1:0);
const copy=x=>JSON.parse(canonical(x));
const counts=(rows,k,states)=>Object.fromEntries(states.map(s=>[s,rows.filter(r=>r[k]===s).length]));
function budget(x){need(enc.encode(canonical(x)).byteLength<=MAX_BYTES,'Owner follow-up artifact exceeds local document budget.');}
function checkFlags(x){need(FLAGS.every(k=>x[k]===false),'Owner follow-up artifact asserts unsupported authority.');}
function sorted(rows,fn,label){need(equal(rows,sort(rows,fn)),label+' order differs.');}
function nullablePin(v){if(v!==null)pin(v);}
function nullableMinute(v){if(v!==null)integer(v,0,P.MAX_MINUTE,'declared due minute');}
function name(v){need(typeof v==='string'&&/^[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(v)&&!v.includes('--'),'Invalid selected skill name.');}
function validateReasonCounts(rows,n){
  need(Array.isArray(rows)&&rows.length<=100,'Invalid bounded blocker reason inventory.');
  index(rows,r=>r.code,'reported reason code');
  for(const r of rows){
    exact(r,['code','case_count'],'reported reason count');D.implementationReviewReason(r.code);
    integer(r.case_count,1,n,'reported reason count');
  }
  sorted(rows,r=>r.code,'Reason');
}
function requiredReview(action){
  return action==='prepare_company_review'?
    ['company_authorization','current_project_and_policy_review','production_tool_scope_review','rollback_and_monitoring_review','independent_source_and_outcome_review']:
    ['owner_review','independent_evidence_review','fresh_shadow_evaluation_after_material_change'];
}
function actionBody(scopePin,row){
  const a=row.selected_next_action;
  need(a!==null&&row.latest_project_return_sha256!==null,'Selected assignment has no retained owner action.');
  return {scope_sha256:scopePin,project_id:row.project_id,skill_name:row.skill_name,
    desired_package_sha256:row.desired_package_sha256,project_return_sha256:row.latest_project_return_sha256,
    implementation_review_sha256:row.implementation_review_sha256,roster_sha256:row.roster_sha256,
    action:a.action,owner_id:a.owner_id,action_review_sha256:a.action_review_sha256,declared_due_minute:a.declared_due_minute};
}
export async function actionIdentity(scopePin,row){return digest(actionBody(scopePin,row));}
async function packetRow(scopePin,row){
  const identity=actionBody(scopePin,row);
  return {...identity,action_sha256:await digest(identity),implementation_stage:row.stage,
    reviewed_case_count:row.reviewed_case_count,returned_case_count:row.returned_case_count,missing_case_count:row.missing_case_count,
    reason_counts:row.reason_counts,historical_risk_return_count:row.historical_risk_return_count,
    required_separate_reviews:requiredReview(identity.action),company_approval_granted:false};
}
async function ownerPacketFromVerified(scopePin,ledger,ledgerPin,report,reportPin,spec){
  exact(spec,['owner_id','coordinator_id','review_record_sha256','declared_issued_minute','selected_assignments'],'selected owner work packet');
  ident(spec.owner_id,'opaque action owner');ident(spec.coordinator_id,'opaque coordinator');pin(spec.review_record_sha256);
  integer(spec.declared_issued_minute,report.declared_review_minute,P.MAX_MINUTE,'declared packet issued minute');
  need(Array.isArray(spec.selected_assignments)&&spec.selected_assignments.length>0&&spec.selected_assignments.length<=MAX_PACKET_ACTIONS,
    'Select a bounded nonempty population of current exact owner actions.');
  const by=index(report.rows,key,'portfolio assignment'),selected=index(spec.selected_assignments,key,'selected owner assignment');
  const rows=[];
  for(const s of selected.values()){
    exact(s,['project_id','skill_name','action_sha256'],'selected exact owner action');
    ident(s.project_id,'opaque project');name(s.skill_name);pin(s.action_sha256);
    const r=by.get(key(s));need(r?.selected_next_action?.owner_id===spec.owner_id,'Selected action is not assigned to this exact owner.');
    const row=await packetRow(scopePin,r);need(row.action_sha256===s.action_sha256,'Selected owner action changed.');
    rows.push(row);
  }
  const ordered=sort(rows,key);
  const result=await seal(PACKET,{scope_sha256:scopePin,portfolio_ledger_sha256:ledgerPin,portfolio_ledger_event_count:ledger.events.length,
    portfolio_report_sha256:reportPin,portfolio_review_minute:report.declared_review_minute,owner_id:spec.owner_id,
    coordinator_id:spec.coordinator_id,review_record_sha256:spec.review_record_sha256,declared_issued_minute:spec.declared_issued_minute,
    action_count:ordered.length,rows:ordered,only_selected_owner_actions_included:true,
    includes_private_instruction_text:false,includes_raw_observation_events:false,includes_source_record_contents:false,
    original_project_evidence_included:false,declared_time_only:true,...flags()},'packet_sha256');
  await inspectOwnerPacket(result,result.packet_sha256);return result;
}
export async function makeOwnerPacket(scope,scopePin,ledger,ledgerPin,report,reportPin,spec,confirmed){
  need(confirmed===true,'Explicit selected owner work packet required.');
  await P.verifyPortfolioReport(report,reportPin,scope,scopePin,ledger,ledgerPin);
  return ownerPacketFromVerified(scopePin,ledger,ledgerPin,report,reportPin,spec);
}
async function validatePacketRow(r,scopePin,owner){
  exact(r,['scope_sha256','project_id','skill_name','desired_package_sha256','project_return_sha256','implementation_review_sha256',
    'roster_sha256','action','owner_id','action_review_sha256','declared_due_minute','action_sha256','implementation_stage',
    'reviewed_case_count','returned_case_count','missing_case_count','reason_counts','historical_risk_return_count',
    'required_separate_reviews','company_approval_granted'],'selected owner packet action');
  need(r.scope_sha256===scopePin&&r.owner_id===owner&&r.company_approval_granted===false,'Selected owner action scope or authority differs.');
  ident(r.project_id,'opaque project');name(r.skill_name);ident(r.owner_id,'opaque owner');
  for(const k of ['desired_package_sha256','project_return_sha256','implementation_review_sha256','roster_sha256','action_review_sha256','action_sha256'])pin(r[k],k);
  nullableMinute(r.declared_due_minute);
  need(D.ACTIONS.includes(r.action)&&D.STATES.includes(r.implementation_stage),'Unknown owner action or review state.');
  integer(r.reviewed_case_count,1,100,'frozen reviewed cases');integer(r.returned_case_count,0,r.reviewed_case_count,'returned cases');
  need(r.missing_case_count===r.reviewed_case_count-r.returned_case_count,'Missing case count differs.');
  integer(r.historical_risk_return_count,0,P.MAX_RETURNS,'historical risk return count');
  validateReasonCounts(r.reason_counts,r.reviewed_case_count);
  const reasons=r.reason_counts.map(x=>D.implementationReviewReason(x.code));
  const state=reasons.some(x=>x.severity==='investigate')?D.STATES[0]:reasons.some(x=>x.severity==='revise')?D.STATES[1]:
    reasons.length?D.STATES[2]:D.STATES[3];
  need(r.implementation_stage===state,'Owner packet does not preserve highest reported risk state.');
  const actions=state===D.STATES[0]?['investigate']:state===D.STATES[3]?['prepare_company_review']:reasons.map(x=>x.suggested_action);
  need(actions.includes(r.action),'Selected owner action does not match reported reasons.');
  need((r.reason_counts.find(x=>x.code==='missing_case_return')?.case_count??0)===r.missing_case_count,'Missing return count differs.');
  need(equal(r.required_separate_reviews,requiredReview(r.action)),'Required separate review inventory differs.');
  const identity=Object.fromEntries(['scope_sha256','project_id','skill_name','desired_package_sha256','project_return_sha256',
    'implementation_review_sha256','roster_sha256','action','owner_id','action_review_sha256','declared_due_minute'].map(k=>[k,r[k]]));
  need(await digest(identity)===r.action_sha256,'Exact owner action digest differs.');
}
/* Owner-side inspection checks shape and the independent packet pin, not
 * the central private portfolio history. Central retention replays that
 * original historical prefix before using any status return.
 */
export async function inspectOwnerPacket(v,expected){
  budget(v);await verify(v,expected,PACKET,'packet_sha256');
  exact(v,['format','scope_sha256','portfolio_ledger_sha256','portfolio_ledger_event_count','portfolio_report_sha256','portfolio_review_minute',
    'owner_id','coordinator_id','review_record_sha256','declared_issued_minute','action_count','rows','only_selected_owner_actions_included',
    'includes_private_instruction_text','includes_raw_observation_events','includes_source_record_contents','original_project_evidence_included',
    'declared_time_only',...FLAGS,'packet_sha256'],'owner work packet');
  checkFlags(v);for(const k of ['scope_sha256','portfolio_ledger_sha256','portfolio_report_sha256','review_record_sha256'])pin(v[k],k);
  ident(v.owner_id,'opaque action owner');ident(v.coordinator_id,'opaque coordinator');
  integer(v.portfolio_ledger_event_count,1,P.MAX_RETURNS,'original portfolio history prefix count');
  integer(v.portfolio_review_minute,0,P.MAX_MINUTE,'declared portfolio review minute');
  integer(v.declared_issued_minute,v.portfolio_review_minute,P.MAX_MINUTE,'declared packet issued minute');
  need(v.only_selected_owner_actions_included===true&&v.declared_time_only===true&&
    ['includes_private_instruction_text','includes_raw_observation_events','includes_source_record_contents','original_project_evidence_included'].every(k=>v[k]===false),
    'Unexpected owner packet disclosure assertions.');
  need(Array.isArray(v.rows)&&v.rows.length>0&&v.rows.length<=MAX_PACKET_ACTIONS&&v.action_count===v.rows.length,'Invalid owner packet population.');
  index(v.rows,key,'owner assignment');index(v.rows,r=>r.action_sha256,'owner action');sorted(v.rows,key,'Owner action');
  for(const r of v.rows)await validatePacketRow(r,v.scope_sha256,v.owner_id);
  return v;
}
async function verifyPacketOnPrefix(scope,scopePin,portfolioLedger,packet,packetPin,cache){
  await inspectOwnerPacket(packet,packetPin);
  need(packet.scope_sha256===scopePin&&packet.portfolio_ledger_event_count<=portfolioLedger.events.length,
    'Owner packet is outside the retained portfolio history.');
  const prefixKey=packet.portfolio_ledger_event_count+'|'+packet.portfolio_ledger_sha256+'|'+packet.portfolio_report_sha256;
  let basis=cache.get(prefixKey);
  if(!basis){
    const ledger=await P.makePortfolioLedger(scope,scopePin,portfolioLedger.events.slice(0,packet.portfolio_ledger_event_count),true);
    need(ledger.ledger_sha256===packet.portfolio_ledger_sha256,'Historical portfolio ledger prefix differs.');
    const report=await P.makePortfolioReport(scope,scopePin,ledger,ledger.ledger_sha256,packet.portfolio_review_minute,true);
    need(report.report_sha256===packet.portfolio_report_sha256,'Historical portfolio report differs.');
    basis={ledger,report};cache.set(prefixKey,basis);
  }
  const rebuilt=await ownerPacketFromVerified(scopePin,basis.ledger,basis.ledger.ledger_sha256,basis.report,basis.report.report_sha256,{
    owner_id:packet.owner_id,coordinator_id:packet.coordinator_id,review_record_sha256:packet.review_record_sha256,
    declared_issued_minute:packet.declared_issued_minute,selected_assignments:packet.rows.map(r=>({project_id:r.project_id,skill_name:r.skill_name,action_sha256:r.action_sha256}))
  });
  need(equal(packet,rebuilt),'Owner packet differs from the original historical portfolio report.');
  return packet;
}
export async function verifyOwnerPacket(scope,scopePin,portfolioLedger,portfolioLedgerPin,packet,packetPin){
  await P.inspectPortfolioLedger(scope,scopePin,portfolioLedger,portfolioLedgerPin);
  return verifyPacketOnPrefix(scope,scopePin,portfolioLedger,packet,packetPin,new Map());
}
function validateStatus(row,packetRow,minimum){
  exact(row,['action_sha256','status','declared_status_minute','status_review_sha256','blocker_code','evidence_sha256s',
    'next_review_due_minute'],'selected returned action status');
  need(row.action_sha256===packetRow.action_sha256&&STATUSES.includes(row.status),'Status belongs to another action or unknown state.');
  integer(row.declared_status_minute,minimum,P.MAX_MINUTE,'declared status minute');pin(row.status_review_sha256,'retained owner review record');
  need(row.blocker_code===null||BLOCKERS.includes(row.blocker_code),'Unknown declared action blocker.');
  need((row.status==='blocked'||row.status==='declined')===(row.blocker_code!==null),'Blocked or declined status requires a reviewed blocker code; other states must not assert one.');
  need(Array.isArray(row.evidence_sha256s)&&row.evidence_sha256s.length<=MAX_EVIDENCE_PINS,'Invalid bounded status evidence inventory.');
  for(const p of row.evidence_sha256s)pin(p,'retained owner evidence');
  need(new Set(row.evidence_sha256s).size===row.evidence_sha256s.length&&equal(row.evidence_sha256s,row.evidence_sha256s.slice().sort()),'Status evidence pins must be exact distinct sorted values.');
  if(row.status==='review_submitted')need(row.evidence_sha256s.length>0,'A submitted review requires at least one independently retained evidence reference.');
  nullableMinute(row.next_review_due_minute);
  if(row.next_review_due_minute!==null)need(row.next_review_due_minute>=row.declared_status_minute,'Next review due minute precedes status.');
  return row;
}
export async function makeOwnerReturn(packet,packetPin,spec,confirmed){
  need(confirmed===true,'Explicit owner-declared status retention required.');
  await inspectOwnerPacket(packet,packetPin);
  exact(spec,['owner_id','review_record_sha256','declared_return_minute','statuses'],'selected owner return declaration');
  need(spec.owner_id===packet.owner_id,'Owner return label differs from selected work packet.');
  pin(spec.review_record_sha256,'independent owner return review');
  integer(spec.declared_return_minute,packet.declared_issued_minute,P.MAX_MINUTE,'declared owner return minute');
  need(Array.isArray(spec.statuses)&&spec.statuses.length>0&&spec.statuses.length<=packet.action_count,'Select a bounded nonempty returned action population.');
  const by=index(packet.rows,r=>r.action_sha256,'packet action'),selected=index(spec.statuses,r=>r.action_sha256,'selected returned status');
  const rows=[];
  for(const s of selected.values()){
    const a=by.get(s.action_sha256);need(a,'Returned action is absent from exact owner packet.');
    validateStatus(s,a,packet.declared_issued_minute);need(s.declared_status_minute<=spec.declared_return_minute,'Status occurs after declared return.');
    rows.push({...copy(s),project_id:a.project_id,skill_name:a.skill_name,desired_package_sha256:a.desired_package_sha256});
  }
  const result=await seal(RETURN,{scope_sha256:packet.scope_sha256,packet_sha256:packetPin,owner_id:spec.owner_id,
    review_record_sha256:spec.review_record_sha256,declared_return_minute:spec.declared_return_minute,
    returned_action_count:rows.length,packet_action_count:packet.action_count,missing_action_count:packet.action_count-rows.length,
    rows:sort(rows,key),owner_status_only:true,includes_original_evidence:false,declared_time_only:true,...flags()},'return_sha256');
  budget(result);return result;
}
export async function inspectOwnerReturn(packet,packetPin,v,expected){
  budget(v);await verify(v,expected,RETURN,'return_sha256');
  const statuses=v.rows.map(r=>Object.fromEntries(['action_sha256','status','declared_status_minute','status_review_sha256','blocker_code','evidence_sha256s','next_review_due_minute'].map(k=>[k,r[k]])));
  const rebuilt=await makeOwnerReturn(packet,packetPin,{owner_id:v.owner_id,review_record_sha256:v.review_record_sha256,
    declared_return_minute:v.declared_return_minute,statuses},true);
  need(equal(v,rebuilt),'Owner return differs from exact selected packet or declared status population.');return v;
}
/* Separate history keyed by exact action digest. A new project return
 * changes the action digest; historical owner work is preserved but cannot
 * satisfy a superseding review or erase a project-level blocker.
 */
async function replay(scope,scopePin,portfolioLedger,events){
  need(Array.isArray(events)&&events.length<=MAX_RETURNS,'Invalid bounded owner status history.');
  const latest=new Map(),history=new Map(),seen=new Set(),packets=new Map(),prefixes=new Map();
  for(const e of events){
    exact(e,['packet','packet_sha256','returned','return_sha256','declared_received_minute','supersedes'],'retained owner status return');
    pin(e.packet_sha256);pin(e.return_sha256);
    if(packets.has(e.packet_sha256))need(equal(packets.get(e.packet_sha256),e.packet),'Repeated owner packet differs.');
    else{await verifyPacketOnPrefix(scope,scopePin,portfolioLedger,e.packet,e.packet_sha256,prefixes);packets.set(e.packet_sha256,e.packet);}
    const v=await inspectOwnerReturn(e.packet,e.packet_sha256,e.returned,e.return_sha256);
    need(!seen.has(e.return_sha256),'Duplicate owner status return.');seen.add(e.return_sha256);
    integer(e.declared_received_minute,v.declared_return_minute,P.MAX_MINUTE,'declared coordinator receipt minute');
    need(Array.isArray(e.supersedes)&&e.supersedes.length===v.rows.length,'Supersession must cover every returned action.');
    const by=index(e.supersedes,x=>x.action_sha256,'superseded owner action');sorted(e.supersedes,x=>x.action_sha256,'Owner supersession');
    for(const row of v.rows){
      const k=row.action_sha256,s=by.get(k),prior=latest.get(k);
      exact(s,['action_sha256','prior_return_sha256'],'superseded owner status');
      nullablePin(s.prior_return_sha256);
      need(s.prior_return_sha256===(prior?.event.return_sha256??null),'Stale or unrelated owner status supersession.');
      if(prior)need(e.declared_received_minute>prior.event.declared_received_minute&&
        row.declared_status_minute>=prior.row.declared_status_minute&&v.declared_return_minute>=prior.event.returned.declared_return_minute,
        'Superseding owner status declares older evidence or receipt.');
      latest.set(k,{event:e,row});
      if(!history.has(k))history.set(k,[]);history.get(k).push({event:e,row});
    }
  }
  return {latest,history};
}
async function ledgerDocument(scopePin,events,replayed){
  const result=await seal(LEDGER,{scope_sha256:scopePin,retained_return_count:events.length,
    distinct_returned_action_count:replayed.latest.size,events:copy(events),
    original_project_evidence_included:false,contains_sensitive_opaque_references:true,declared_time_only:true,...flags()},'ledger_sha256');
  budget(result);return result;
}
export async function makeOwnerLedger(scope,scopePin,portfolioLedger,portfolioLedgerPin,events,confirmed){
  need(confirmed===true,'Explicit owner status history retention required.');
  await P.inspectPortfolioLedger(scope,scopePin,portfolioLedger,portfolioLedgerPin);budget(events);
  return ledgerDocument(scopePin,events,await replay(scope,scopePin,portfolioLedger,events));
}
async function checkedLedger(scope,scopePin,portfolioLedger,portfolioLedgerPin,ledger,ledgerPin){
  await P.inspectPortfolioLedger(scope,scopePin,portfolioLedger,portfolioLedgerPin);
  budget(ledger);await verify(ledger,ledgerPin,LEDGER,'ledger_sha256');
  const state=await replay(scope,scopePin,portfolioLedger,ledger.events);
  need(equal(ledger,await ledgerDocument(scopePin,ledger.events,state)),'Owner status history differs from exact retained returns.');
  return state;
}
export async function inspectOwnerLedger(scope,scopePin,portfolioLedger,portfolioLedgerPin,ledger,ledgerPin){
  await checkedLedger(scope,scopePin,portfolioLedger,portfolioLedgerPin,ledger,ledgerPin);return ledger;
}
export function currentOwnerSupersession(ledger,returned){
  return sort(returned.rows.map(r=>({action_sha256:r.action_sha256,prior_return_sha256:ledger.events
    .filter(e=>e.returned.rows.some(s=>s.action_sha256===r.action_sha256)).at(-1)?.return_sha256??null})),r=>r.action_sha256);
}
export async function appendOwnerReturn(scope,scopePin,portfolioLedger,portfolioLedgerPin,ledger,ledgerPin,event,confirmed){
  need(confirmed===true,'Explicit owner status return and supersession retention required.');
  await checkedLedger(scope,scopePin,portfolioLedger,portfolioLedgerPin,ledger,ledgerPin);
  need(ledger.events.length<MAX_RETURNS,'Owner status history is full; retain it and review a new campaign.');
  return makeOwnerLedger(scope,scopePin,portfolioLedger,portfolioLedgerPin,[...ledger.events,copy(event)],true);
}
export async function makeOwnerFollowup(scope,scopePin,portfolioLedger,portfolioLedgerPin,report,reportPin,ledger,ledgerPin,confirmed){
  need(confirmed===true,'Explicit complete owner follow-up reconciliation required.');
  await P.verifyPortfolioReport(report,reportPin,scope,scopePin,portfolioLedger,portfolioLedgerPin);
  const {latest,history}=await checkedLedger(scope,scopePin,portfolioLedger,portfolioLedgerPin,ledger,ledgerPin);
  need(ledger.events.every(e=>e.declared_received_minute<=report.declared_review_minute),'Portfolio review minute precedes retained owner return.');
  const rows=[],current=new Set();
  for(const r of report.rows){
    const id=r.selected_next_action===null?null:await actionIdentity(scopePin,r);
    if(id!==null)current.add(id);
    const returned=id===null?null:latest.get(id),status=returned?.row??null;
    rows.push({project_id:r.project_id,skill_name:r.skill_name,desired_package_sha256:r.desired_package_sha256,
      implementation_stage:r.stage,project_return_sha256:r.latest_project_return_sha256,
      selected_next_action:r.selected_next_action,action_sha256:id,
      action_due_state:r.action_due_state,owner_status:id===null?'no_owner_action':status?.status??'awaiting_owner_return',
      latest_owner_return_sha256:returned?.event.return_sha256??null,
      declared_status_minute:status?.declared_status_minute??null,declared_owner_receipt_minute:returned?.event.declared_received_minute??null,
      status_review_sha256:status?.status_review_sha256??null,blocker_code:status?.blocker_code??null,evidence_reference_count:status?.evidence_sha256s.length??0,
      next_review_due_minute:status?.next_review_due_minute??null,retained_status_count:id===null?0:history.get(id)?.length??0,
      fresh_project_review_required:status?.status==='review_submitted',company_approval_granted:false});
  }
  const stale=sort([...latest.entries()].filter(([id])=>!current.has(id)).map(([id,{event,row}])=>({
    action_sha256:id,project_id:row.project_id,skill_name:row.skill_name,desired_package_sha256:row.desired_package_sha256,
    owner_id:event.returned.owner_id,latest_owner_return_sha256:event.return_sha256,last_declared_status:row.status,
    last_declared_received_minute:event.declared_received_minute,retained_status_count:history.get(id).length,
    not_current_assignment:true,company_approval_granted:false
  })),r=>r.action_sha256);
  const assigned=rows.filter(r=>r.action_sha256!==null),owners=sort([...new Set(assigned.map(r=>r.selected_next_action.owner_id))].map(owner_id=>{
    const own=assigned.filter(r=>r.selected_next_action.owner_id===owner_id);
    return {owner_id,assigned_action_count:own.length,owner_status_counts:counts(own,'owner_status',STATUSES.concat(['awaiting_owner_return'])),
      past_declared_due_count:own.filter(r=>r.action_due_state==='past_declared_due').length};
  }),r=>r.owner_id);
  const result=await seal(REPORT,{scope_sha256:scopePin,portfolio_ledger_sha256:portfolioLedgerPin,portfolio_report_sha256:reportPin,
    owner_ledger_sha256:ledgerPin,declared_review_minute:report.declared_review_minute,assignment_count:rows.length,
    current_owner_action_count:assigned.length,current_owner_return_count:assigned.filter(r=>r.latest_owner_return_sha256!==null).length,
    stale_historical_action_count:stale.length,owner_status_counts:counts(rows,'owner_status',FOLLOWUP_STATES),owners,rows,
    historical_noncurrent_actions:stale,original_project_evidence_included:false,owner_status_does_not_change_implementation_stage:true,
    declared_time_only:true,...flags()},'report_sha256');
  budget(result);return result;
}
export async function verifyOwnerFollowup(v,expected,scope,scopePin,portfolioLedger,portfolioLedgerPin,report,reportPin,ledger,ledgerPin){
  budget(v);await verify(v,expected,REPORT,'report_sha256');
  need(equal(v,await makeOwnerFollowup(scope,scopePin,portfolioLedger,portfolioLedgerPin,report,reportPin,ledger,ledgerPin,true)),
    'Owner follow-up report differs from exact current portfolio and history.');
  return v;
}
