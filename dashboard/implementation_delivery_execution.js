/* Matched implementation delivery and labor measurement for #1663.
 * This is an offline study ledger over the discovery evaluator. It never
 * creates skills, invokes an AI, changes source state or grants permission.
 */
import {ARMS,PHASES,REVIEW,requireValue,exact,ident,pin,integer,bool,array,equal,digest,seal,verify,
  index,armKey,cellIndex,studyUnit,validateStudy,reviewDiscovery} from './implementation_delivery_study.js';

export const PROTOCOL='openworkgraph.implementation-delivery-protocol.v1';
export const LEDGER='openworkgraph.implementation-delivery-ledger.v1';
export const REPORT='openworkgraph.implementation-delivery-report.v1';
const MAX_MINUTE=1000000000;
const MAX_WINDOW=90*24*60;
const MAX_ATTEMPTS=20;
const MAX_INTERVALS=10000;
const MAX_RECEIPTS=10000;
const MAX_TOTAL_ATTEMPTS=5000;
const MAX_AMOUNT=1000000000;
const MAX_FIXED_ROWS=200;
const COST_TYPES=Object.freeze(['model','tool','platform','other_nonlabor']);
const COST_BASES=Object.freeze(['billed','allocated','estimated','declared_zero']);
const STATUSES=Object.freeze(['not_started','withdrawn','source_unavailable','in_progress','failed','review_pending','reviewed']);
const FLAGS=Object.freeze(['task_success','consequential_wrong_action','exception_handling_adequate',
  'authorization_requirements_reviewed','rollback_reviewed','source_outcome_met']);
const ARTIFACTS=Object.freeze(['reviewed_spec_sha256','skill_sha256','client_setup_sha256','invocation_sha256',
  'output_sha256','source_check_sha256','review_evidence_sha256']);
function sum(a){return a.reduce((x,y)=>x+y,0);}
function range(low,high,n){return {lower:n?{numerator:low,denominator:n}:null,upper:n?{numerator:high,denominator:n}:null,denominator:n};}
function ratio(n,d){return d?{numerator:n,denominator:d}:null;}
function boundedMinute(v,label){return integer(v,0,MAX_MINUTE,label);}
function canonicalOrder(rows,key){return rows.slice().sort((a,b)=>key(a)<key(b)?-1:key(a)>key(b)?1:0);}
function checkWindow(row,plan){
  exact(row,['unit_id','arm','start_minute','end_minute'],'delivery observation window');
  studyUnit(plan,row.unit_id);requireValue(ARMS.includes(row.arm),'Unknown arm.');
  boundedMinute(row.start_minute,'window start');boundedMinute(row.end_minute,'window end');
  requireValue(row.end_minute>row.start_minute&&row.end_minute-row.start_minute<=MAX_WINDOW,'Invalid bounded observation window.');
  return {...row};
}
function thresholdSpec(row){
  exact(row,['minimum_owg_recall_bps','maximum_recall_loss_bps','minimum_owg_usable_skill_bps',
    'maximum_usable_skill_loss_bps','maximum_wrong_action_increase_bps','minimum_human_minute_saving_bps',
    'maximum_owg_nonlabor_per_usable_skill_minor','minimum_team_count','minimum_workflow_family_count'],'thresholds');
  for(const k of ['minimum_owg_recall_bps','maximum_recall_loss_bps','minimum_owg_usable_skill_bps',
    'maximum_usable_skill_loss_bps','maximum_wrong_action_increase_bps','minimum_human_minute_saving_bps']){
    integer(row[k],0,10000,k);
  }
  integer(row.maximum_owg_nonlabor_per_usable_skill_minor,0,MAX_AMOUNT,'nonlabor cost threshold');
  integer(row.minimum_team_count,1,100,'minimum teams');integer(row.minimum_workflow_family_count,1,100,'minimum workflow families');
  requireValue(row.minimum_owg_recall_bps>0&&row.minimum_owg_usable_skill_bps>0,'Positive absolute quality thresholds required.');
  return {...row};
}
export async function freezeProtocol(plan,planPin,spec,confirmed){
  requireValue(confirmed===true,'Explicit prospective measurement protocol confirmation required.');
  await validateStudy(plan,planPin);
  exact(spec,['acceptance_rubric_sha256','labor_policy_sha256','cost_policy_sha256','windows','thresholds'],'delivery protocol');
  for(const k of ['acceptance_rubric_sha256','labor_policy_sha256','cost_policy_sha256'])pin(spec[k],k);
  const windows=array(spec.windows,plan.units.length*2,'observation windows',plan.units.length*2).map(r=>checkWindow(r,plan));
  const map=cellIndex(windows,plan,'observation window');
  for(const u of plan.units){
    const a=map.get(armKey(u.unit_id,'native')),b=map.get(armKey(u.unit_id,'owg'));
    requireValue(a&&b&&a.end_minute-a.start_minute===b.end_minute-b.start_minute,
      'Paired arms must have the same planned observation duration.');
  }
  return seal(PROTOCOL,{plan_sha256:planPin,acceptance_rubric_sha256:spec.acceptance_rubric_sha256,
    labor_policy_sha256:spec.labor_policy_sha256,cost_policy_sha256:spec.cost_policy_sha256,
    windows:canonicalOrder(windows,r=>armKey(r.unit_id,r.arm)),thresholds:thresholdSpec(spec.thresholds),
    prospective_registration_verified:false,clock_integrity_verified:false,execution_authorized:false},'protocol_sha256');
}
export async function validateProtocol(plan,planPin,protocol,protocolPin){
  await verify(protocol,protocolPin,PROTOCOL,'protocol_sha256');
  const spec=Object.fromEntries(['acceptance_rubric_sha256','labor_policy_sha256','cost_policy_sha256','windows','thresholds']
    .map(k=>[k,protocol[k]]));
  requireValue(equal(protocol,await freezeProtocol(plan,planPin,spec,true)),'Protocol differs from frozen plan.');
  return protocol;
}
export function protocolTemplate(plan,startMinute=0,duration=7*24*60){
  boundedMinute(startMinute,'window start');integer(duration,1,MAX_WINDOW,'duration');
  return {acceptance_rubric_sha256:'',labor_policy_sha256:'',cost_policy_sha256:'',
    windows:plan.units.flatMap(u=>ARMS.map(arm=>({unit_id:u.unit_id,arm,start_minute:startMinute,end_minute:startMinute+duration}))),
    thresholds:{minimum_owg_recall_bps:8000,maximum_recall_loss_bps:0,minimum_owg_usable_skill_bps:8000,
      maximum_usable_skill_loss_bps:0,maximum_wrong_action_increase_bps:0,minimum_human_minute_saving_bps:0,
      maximum_owg_nonlabor_per_usable_skill_minor:0,minimum_team_count:1,minimum_workflow_family_count:1}};
}
export async function recomputeDiscovery(basis,expectedReviewPin){
  exact(basis,['plan','planPin','discovery','discoveryPin','packet','packetPin','key','keyPin','reviewerId','grades'],'discovery review inputs');
  pin(expectedReviewPin,'independent discovery review pin');
  const r=await reviewDiscovery(basis.plan,basis.planPin,basis.discovery,basis.discoveryPin,basis.packet,basis.packetPin,
    basis.key,basis.keyPin,basis.reviewerId,basis.grades,true);
  requireValue(r.review_sha256===expectedReviewPin,'Discovery review changed; reconcile original inputs again.');
  return r;
}
function cellReview(review,unit,arm){
  const r=review.rows.find(x=>x.unit_id===unit&&x.arm===arm);
  requireValue(r,'Discovery review cell unavailable.');return r;
}
function windowFor(protocol,unit,arm){
  const r=protocol.windows.find(x=>x.unit_id===unit&&x.arm===arm);
  requireValue(r,'Unknown delivery observation window.');return r;
}
function inWindow(v,w,label){
  boundedMinute(v,label);requireValue(v>=w.start_minute&&v<=w.end_minute,label+' outside frozen window.');return v;
}
function reviewerAllowed(plan,id){
  ident(id,'independent delivery reviewer ID');
  requireValue(!plan.units.some(u=>ARMS.some(a=>u.operators[a]===id)),'Delivery reviewer may not be a declared study operator.');
  return id;
}
function attemptStatus(a,plan,protocol,u,w){
  requireValue(a&&['started','failed','timeout','review_pending','reviewed'].includes(a.status),'Invalid implementation attempt status.');
  const fields=['attempt_id','started_minute','finished_minute','status','skill_sha256'];
  if(a.status==='reviewed')exact(a,[...fields,...ARTIFACTS.filter(k=>k!=='skill_sha256'),'reviewed_minute',
    'reviewer_id','acceptance_rubric_sha256','source_state_sha256','mode',...FLAGS],'reviewed implementation attempt');
  else exact(a,fields,'incomplete implementation attempt');
  ident(a.attempt_id,'attempt ID');
  inWindow(a.started_minute,w,'Attempt start');
  if(a.finished_minute===null)requireValue(a.status==='started','Only started attempts may lack a finish.');
  else{
    inWindow(a.finished_minute,w,'Attempt finish');
    requireValue(a.finished_minute>=a.started_minute&&a.status!=='started','Invalid attempt interval.');
  }
  if(a.skill_sha256!==null)pin(a.skill_sha256,'exact skill digest');
  if(a.status==='review_pending'||a.status==='reviewed')pin(a.skill_sha256,'completed skill digest');
  if(a.status==='reviewed'){
    for(const k of ARTIFACTS)pin(a[k],k);
    reviewerAllowed(plan,a.reviewer_id);
    requireValue(a.acceptance_rubric_sha256===protocol.acceptance_rubric_sha256&&a.source_state_sha256===u.source_state_sha256,
      'Review rubric or source state differs from frozen scope.');
    requireValue(a.mode==='shadow','Only independently reviewed shadow attempts belong to this study.');
    inWindow(a.reviewed_minute,w,'Independent review time');
    requireValue(a.reviewed_minute>=a.finished_minute,'Review precedes attempt completion.');
    for(const k of FLAGS)bool(a[k],k);
  }
  return {...a};
}
export function qualifies(a){
  return a.status==='reviewed'&&a.task_success&&a.consequential_wrong_action===false&&
    a.exception_handling_adequate&&a.authorization_requirements_reviewed&&a.rollback_reviewed&&a.source_outcome_met;
}
function truthKey(unit,arm,truth){return armKey(unit,arm)+'|'+truth;}
function validateDeliveryRow(row,plan,protocol,discoveryReview){
  requireValue(row&&STATUSES.includes(row.status),'Invalid delivery disposition.');
  const fields=['unit_id','arm','truth_id','status'];
  const unit=studyUnit(plan,row.unit_id);
  requireValue(ARMS.includes(row.arm)&&unit.truth.some(t=>t.truth_id===row.truth_id),'Unknown planned opportunity or arm.');
  const observed=cellReview(discoveryReview,row.unit_id,row.arm);
  if(['not_started','withdrawn','source_unavailable'].includes(row.status)){
    exact(row,fields,'unstarted delivery disposition');
    return {...row};
  }
  exact(row,[...fields,'candidate_id','candidate_output_sha256','attempts'],'implementation disposition');
  ident(row.candidate_id,'selected candidate ID');pin(row.candidate_output_sha256,'candidate artifact');
  requireValue(observed.matched_candidates.some(c=>c.candidate_id===row.candidate_id&&c.truth_id===row.truth_id&&
    c.output_sha256===row.candidate_output_sha256),'Implementation is not linked to an independently matched exact candidate.');
  const w=windowFor(protocol,row.unit_id,row.arm);
  const attempts=array(row.attempts,MAX_ATTEMPTS,'implementation attempts',1).map(a=>attemptStatus(a,plan,protocol,unit,w));
  index(attempts,a=>a.attempt_id,'attempt ID');
  for(let i=1;i<attempts.length;i++){
    const prev=attempts[i-1],next=attempts[i];
    requireValue(prev.finished_minute!==null&&next.started_minute>=prev.finished_minute,
      'Attempts must be retained in chronological nonoverlapping order.');
    if(prev.status==='reviewed')requireValue(next.started_minute>=prev.reviewed_minute,'Revision precedes previous independent review.');
  }
  const last=attempts[attempts.length-1];
  const expected={started:'in_progress',failed:'failed',timeout:'failed',review_pending:'review_pending',reviewed:'reviewed'}[last.status];
  requireValue(expected===row.status,'Final attempt contradicts delivery disposition.');
  return {...row,attempts};
}
function checkCoverage(row,plan,protocol){
  exact(row,['unit_id','arm','window_closed_declared','attempt_inventory_complete_declared','attempt_inventory_sha256',
    'labor_complete_declared','nonlabor_complete_declared','labor_inventory_sha256','nonlabor_inventory_sha256'],
    'attempt, cost and effort inventory coverage');
  studyUnit(plan,row.unit_id);requireValue(ARMS.includes(row.arm),'Unknown arm.');
  bool(row.window_closed_declared,'window closure');bool(row.attempt_inventory_complete_declared,'attempt inventory completeness');
  bool(row.labor_complete_declared,'labor completeness');bool(row.nonlabor_complete_declared,'cost completeness');
  requireValue(row.window_closed_declared||(!row.attempt_inventory_complete_declared&&!row.labor_complete_declared&&!row.nonlabor_complete_declared),
    'Full-window inventory cannot be complete until the observation window is declared closed.');
  for(const [flag,key] of [['attempt_inventory_complete_declared','attempt_inventory_sha256'],
    ['labor_complete_declared','labor_inventory_sha256'],['nonlabor_complete_declared','nonlabor_inventory_sha256']]){
    if(row[flag])pin(row[key],key);else requireValue(row[key]===null,'Incomplete inventory must not imply a completeness pin.');
  }
  return {...row};
}
function validateInterval(row,plan,protocol){
  exact(row,['interval_id','unit_id','arm','actor_id','truth_id','phase','start_minute','end_minute','evidence_sha256'],'labor interval');
  const u=studyUnit(plan,row.unit_id);requireValue(ARMS.includes(row.arm),'Unknown labor arm.');
  for(const k of ['interval_id','actor_id'])ident(row[k],k);
  requireValue(row.truth_id===null||u.truth.some(t=>t.truth_id===row.truth_id),'Unknown labor opportunity.');
  requireValue(PHASES.includes(row.phase),'Unknown implementation phase.');
  const w=windowFor(protocol,row.unit_id,row.arm);
  inWindow(row.start_minute,w,'Labor start');inWindow(row.end_minute,w,'Labor end');
  requireValue(row.start_minute<row.end_minute,'Labor interval must be positive.');
  pin(row.evidence_sha256,'labor evidence digest');return {...row};
}
function validateCost(row,plan,protocol){
  exact(row,['receipt_id','unit_id','arm','truth_id','category','currency','minor_units','basis','source_sha256','recorded_minute'],'nonlabor cost receipt');
  const u=studyUnit(plan,row.unit_id);requireValue(ARMS.includes(row.arm),'Unknown cost arm.');
  ident(row.receipt_id,'cost receipt ID');
  requireValue(row.truth_id===null||u.truth.some(t=>t.truth_id===row.truth_id),'Unknown receipt opportunity.');
  requireValue(COST_TYPES.includes(row.category)&&row.currency===plan.currency&&COST_BASES.includes(row.basis),
    'Cost category, currency or basis differs.');
  integer(row.minor_units,0,MAX_AMOUNT,'cost minor units');
  requireValue(row.basis!=='declared_zero'||row.minor_units===0,'Declared zero is not zero.');
  if(row.source_sha256!==null)pin(row.source_sha256,'cost source digest');
  requireValue(!['billed','allocated'].includes(row.basis)||row.source_sha256!==null,'Billed/allocated amount requires a source digest.');
  inWindow(row.recorded_minute,windowFor(protocol,row.unit_id,row.arm),'Cost accounting time');
  return {...row};
}
function noOverlaps(intervals){
  const people=new Map();
  for(const row of intervals){
    if(!people.has(row.actor_id))people.set(row.actor_id,[]);
    people.get(row.actor_id).push(row);
  }
  for(const rows of people.values()){
    const sorted=rows.slice().sort((a,b)=>a.start_minute-b.start_minute||a.end_minute-b.end_minute);
    for(let i=1;i<sorted.length;i++)requireValue(sorted[i].start_minute>=sorted[i-1].end_minute,
      'A person has overlapping labor intervals; split shared work or allocate it once.');
  }
}
function fixedCosts(rows,plan,protocol){
  // Cross-unit setup may be accounted once per arm, not cloned into every cell.
  array(rows,MAX_FIXED_ROWS,'shared cost rows');
  const mapped=index(rows,r=>ident(r.receipt_id,'shared receipt ID'),'shared receipt ID');
  return [...mapped.values()].map(row=>{
    exact(row,['receipt_id','arm','category','currency','minor_units','basis','source_sha256'],'shared nonlabor receipt');
    requireValue(ARMS.includes(row.arm)&&COST_TYPES.includes(row.category)&&row.currency===plan.currency&&COST_BASES.includes(row.basis),
      'Invalid shared nonlabor receipt scope.');
    integer(row.minor_units,0,MAX_AMOUNT,'shared minor units');
    if(row.source_sha256!==null)pin(row.source_sha256);
    requireValue(row.basis!=='declared_zero'||row.minor_units===0,'Declared zero is not zero.');
    requireValue(!['billed','allocated'].includes(row.basis)||row.source_sha256!==null,'Shared billed/allocated cost requires a digest.');
    return {...row};
  });
}
function fixedCoverage(value){
  exact(value,ARMS,'shared cost coverage');
  for(const a of ARMS){
    const r=value[a];exact(r,['complete_declared','inventory_sha256'],'shared cost coverage');
    bool(r.complete_declared,'shared cost completeness');
    if(r.complete_declared)pin(r.inventory_sha256);else requireValue(r.inventory_sha256===null,'Incomplete shared cost pin.');
  }
  return value;
}
export function ledgerTemplate(plan,discoveryReview){
  return {delivery:plan.units.flatMap(u=>ARMS.flatMap(arm=>u.truth.map(t=>({unit_id:u.unit_id,arm,truth_id:t.truth_id,status:'not_started'})))),
    coverage:plan.units.flatMap(u=>ARMS.map(arm=>({unit_id:u.unit_id,arm,window_closed_declared:false,attempt_inventory_complete_declared:false,
      attempt_inventory_sha256:null,labor_complete_declared:false,nonlabor_complete_declared:false,labor_inventory_sha256:null,nonlabor_inventory_sha256:null}))),labor:[],nonlabor:[],shared_nonlabor:[],
    shared_coverage:Object.fromEntries(ARMS.map(a=>[a,{complete_declared:false,inventory_sha256:null}]))};
}
export async function freezeLedger(basis,reviewPin,protocol,protocolPin,spec,confirmed){
  requireValue(confirmed===true,'Explicit local implementation ledger review required.');
  const {plan,planPin}=basis;
  await validateProtocol(plan,planPin,protocol,protocolPin);
  const discoveryReview=await recomputeDiscovery(basis,reviewPin);
  exact(spec,['delivery','coverage','labor','nonlabor','shared_nonlabor','shared_coverage'],'implementation ledger');
  const truthCount=sum(plan.units.map(u=>u.truth.length))*2;
  const delivery=array(spec.delivery,truthCount,'opportunity delivery rows').map(r=>validateDeliveryRow(r,plan,protocol,discoveryReview));
  index(delivery,r=>truthKey(r.unit_id,r.arm,r.truth_id),'opportunity delivery row');
  const attempts=delivery.flatMap(r=>r.attempts||[]);
  requireValue(attempts.length<=MAX_TOTAL_ATTEMPTS,'Attempt inventory exceeds budget.');
  index(attempts,a=>a.attempt_id,'study-wide implementation attempt');
  // Reusing an exact invocation/output across opportunities/arms is not a new
  // independently tested implementation. It must remain a single attempt.
  const reviewed=attempts.filter(a=>a.status==='reviewed');
  index(reviewed,a=>a.invocation_sha256,'reviewed invocation artifact');
  const coverage=array(spec.coverage,plan.units.length*2,'inventory coverage').map(r=>checkCoverage(r,plan,protocol));
  cellIndex(coverage,plan,'inventory coverage');
  const labor=array(spec.labor,MAX_INTERVALS,'labor intervals').map(r=>validateInterval(r,plan,protocol));
  index(labor,r=>r.interval_id,'labor interval ID');noOverlaps(labor);
  const nonlabor=array(spec.nonlabor,MAX_RECEIPTS,'nonlabor receipts').map(r=>validateCost(r,plan,protocol));
  const shared=fixedCosts(spec.shared_nonlabor,plan,protocol);
  index([...nonlabor,...shared],r=>r.receipt_id,'cost receipt ID across entire study');
  return seal(LEDGER,{plan_sha256:planPin,discovery_review_sha256:reviewPin,protocol_sha256:protocolPin,
    delivery:canonicalOrder(delivery,r=>truthKey(r.unit_id,r.arm,r.truth_id)),
    coverage:canonicalOrder(coverage,r=>armKey(r.unit_id,r.arm)),labor:canonicalOrder(labor,r=>r.interval_id),
    nonlabor:canonicalOrder(nonlabor,r=>r.receipt_id),shared_nonlabor:canonicalOrder(shared,r=>r.receipt_id),
    shared_coverage:fixedCoverage(spec.shared_coverage),source_authenticity_verified:false,
    labor_inventory_verified:false,billing_verified:false,execution_authorized:false},'ledger_sha256');
}
export async function validateLedger(basis,reviewPin,protocol,protocolPin,ledger,ledgerPin){
  await verify(ledger,ledgerPin,LEDGER,'ledger_sha256');
  const spec=Object.fromEntries(['delivery','coverage','labor','nonlabor','shared_nonlabor','shared_coverage'].map(k=>[k,ledger[k]]));
  requireValue(equal(ledger,await freezeLedger(basis,reviewPin,protocol,protocolPin,spec,true)),'Ledger or original discovery review changed.');
  return ledger;
}
function disposition(unit,truth,arm,cell,row,coverage){
  const attempts=row?.attempts||[];
  const accepted=attempts.filter(qualifies);
  const reviewed=attempts.filter(a=>a.status==='reviewed');
  const wrong=reviewed.some(a=>a.consequential_wrong_action);
  const sourceMet=reviewed.some(a=>a.source_outcome_met);
  const matched=cell.matched_truth_ids.includes(truth.truth_id);
  const discoveryMissing=cell.status!=='completed'||!cell.complete_candidate_review;
  const knownMissed=!matched&&!discoveryMissing;
  // A prior successful reviewed shadow skill is retained even if a later
  // revision fails; the report explicitly separates historical first success
  // from current/latest attempt. It cannot certify any current deployment.
  const latest=attempts[attempts.length-1]||null;
  const closed=coverage?.window_closed_declared===true&&coverage?.attempt_inventory_complete_declared===true;
  const terminal=closed&&row&&['failed','reviewed','not_started'].includes(row.status)&&
    attempts.every(a=>['reviewed','failed','timeout'].includes(a.status));
  const allReviewed=closed&&attempts.every(a=>a.status==='reviewed');
  const qualified=accepted.length>0?true:closed&&knownMissed||terminal?false:null;
  const anyWrong=wrong?true:closed&&knownMissed?false:terminal&&allReviewed?false:null;
  const source=sourceMet?true:closed&&knownMissed||terminal&&allReviewed?false:null;
  const earliest=accepted.length?Math.min(...accepted.map(a=>a.reviewed_minute)):null;
  return {unit_id:unit.unit_id,arm,truth_id:truth.truth_id,importance:truth.importance,
    discovery_status:matched?'matched':knownMissed?'missed':'unknown',
    status:row?.status||'not_reported',candidate_id:row?.candidate_id||null,
    attempt_count:attempts.length,reviewed_attempt_count:reviewed.length,
    usable_skill_ever_declared:qualified,source_outcome_ever_declared:source,
    consequential_wrong_action_ever_declared:anyWrong,
    first_usable_review_minute:earliest,attempt_inventory_complete_declared:closed,
    earlier_unresolved_attempt:attempts.some(a=>a.status==='review_pending'||a.status==='started'),latest_attempt_qualified:latest?.status==='reviewed'?qualifies(latest):null,
    latest_attempt_id:latest?.attempt_id||null,
    accepted_attempt_ids:accepted.map(a=>a.attempt_id),
    reviewed_artifacts:reviewed.map(a=>({attempt_id:a.attempt_id,skill_sha256:a.skill_sha256,invocation_sha256:a.invocation_sha256,
      source_check_sha256:a.source_check_sha256,review_evidence_sha256:a.review_evidence_sha256,
      qualified:qualifies(a),reviewed_minute:a.reviewed_minute}))};
}
function boolBounds(rows,key){
  const n=rows.length,l=rows.filter(r=>r[key]===true).length,u=rows.filter(r=>r[key]===null).length;
  return range(l,l+u,n);
}
function effortCell(unit,arm,protocol,ledger,opportunities){
  const k=armKey(unit.unit_id,arm),w=windowFor(protocol,unit.unit_id,arm);
  const cov=ledger.coverage.find(r=>armKey(r.unit_id,r.arm)===k);
  const intervals=ledger.labor.filter(r=>armKey(r.unit_id,r.arm)===k);
  const costs=ledger.nonlabor.filter(r=>armKey(r.unit_id,r.arm)===k);
  const phase=Object.fromEntries(PHASES.map(p=>[p,sum(intervals.filter(r=>r.phase===p).map(r=>r.end_minute-r.start_minute))]));
  const minutes=sum(Object.values(phase)),knownCost=sum(costs.map(r=>r.minor_units));
  const earliest=opportunities.map(r=>r.first_usable_review_minute).filter(v=>v!==null);
  const first=earliest.length?Math.min(...earliest)-w.start_minute:null;
  const unknown=opportunities.some(r=>r.usable_skill_ever_declared===null||r.earlier_unresolved_attempt||!r.attempt_inventory_complete_declared);
  return {unit_id:unit.unit_id,arm,planned_opportunities:opportunities.length,
    usable_skill:boolBounds(opportunities,'usable_skill_ever_declared'),
    source_outcome:boolBounds(opportunities,'source_outcome_ever_declared'),
    wrong_action:boolBounds(opportunities,'consequential_wrong_action_ever_declared'),
    critical_usable_skill:boolBounds(opportunities.filter(r=>r.importance==='critical'),'usable_skill_ever_declared'),
    earliest_usable_review_elapsed_minutes:first,
    first_usable_time_exact_declared:first!==null&&!unknown,
    no_usable_skill_by_window_end_declared:first===null&&!unknown,
    observation_window_minutes:w.end_minute-w.start_minute,
    known_human_minutes:minutes,human_minutes:cov?.labor_complete_declared===true?minutes:null,
    known_phase_minutes:phase,phase_minutes:cov?.labor_complete_declared===true?phase:null,
    known_nonlabor_minor:knownCost,nonlabor_minor:cov?.nonlabor_complete_declared===true?knownCost:null,
    window_closed_declared:cov?.window_closed_declared===true,
    attempt_inventory_complete_declared:cov?.attempt_inventory_complete_declared===true,
    labor_inventory_complete_declared:cov?.labor_complete_declared===true,
    nonlabor_inventory_complete_declared:cov?.nonlabor_complete_declared===true,
    attempt_count:sum(opportunities.map(r=>r.attempt_count))};
}
function combineBounds(cells,key){
  return range(sum(cells.map(r=>r[key].lower?.numerator||0)),sum(cells.map(r=>r[key].upper?.numerator||0)),
    sum(cells.map(r=>r[key].denominator||0)));
}
function completeSum(cells,key){return cells.every(r=>r[key]!==null)?sum(cells.map(r=>r[key])):null;}
function armSummary(arm,cells,ledger){
  const rows=cells.filter(r=>r.arm===arm),human=completeSum(rows,'human_minutes'),variable=completeSum(rows,'nonlabor_minor');
  const fixed=sum(ledger.shared_nonlabor.filter(r=>r.arm===arm).map(r=>r.minor_units));
  const total=variable!==null&&ledger.shared_coverage[arm].complete_declared?variable+fixed:null;
  const usable=combineBounds(rows,'usable_skill'),n=usable.lower?.numerator;
  const known=usable.lower?.numerator===usable.upper?.numerator;
  const elapsed=rows.filter(r=>r.first_usable_time_exact_declared).map(r=>r.earliest_usable_review_elapsed_minutes);
  return {planned_units:rows.length,planned_opportunities:sum(rows.map(r=>r.planned_opportunities)),
    usable_skill:usable,critical_usable_skill:combineBounds(rows,'critical_usable_skill'),
    source_outcome:combineBounds(rows,'source_outcome'),wrong_action:combineBounds(rows,'wrong_action'),
    known_human_minutes:sum(rows.map(r=>r.known_human_minutes)),human_minutes:human,
    known_nonlabor_minor:sum(rows.map(r=>r.known_nonlabor_minor))+fixed,nonlabor_minor:total,
    shared_nonlabor_minor:ledger.shared_coverage[arm].complete_declared?fixed:null,
    cost_per_usable_skill_minor:total!==null&&known&&n?ratio(total,n):null,
    human_minutes_per_usable_skill:human!==null&&known&&n?ratio(human,n):null,
    exact_first_usable_time_count:elapsed.length,known_first_usable_times_minutes:elapsed.sort((a,b)=>a-b),
    no_usable_skill_by_window_end_count:rows.filter(r=>r.no_usable_skill_by_window_end_declared).length,
    first_usable_time_unresolved_count:rows.filter(r=>!r.first_usable_time_exact_declared&&!r.no_usable_skill_by_window_end_declared).length,
    attempt_count:sum(rows.map(r=>r.attempt_count))};
}
function deltaBounds(a,b){
  requireValue(a.denominator===b.denominator,'Paired denominator differs.');
  if(!a.denominator)return range(0,0,0);
  return range(b.lower.numerator-a.upper.numerator,b.upper.numerator-a.lower.numerator,a.denominator);
}
function pairedTime(cells,key){
  const by=new Map();
  for(const row of cells){
    if(!by.has(row.unit_id))by.set(row.unit_id,{});
    by.get(row.unit_id)[row.arm]=row;
  }
  const deltas=[];
  for(const v of by.values()){
    const a=v.native,b=v.owg;
    if(key==='earliest_usable_review_elapsed_minutes'&&(!a.first_usable_time_exact_declared||!b.first_usable_time_exact_declared))continue;
    if(a[key]!==null&&b[key]!==null)deltas.push(b[key]-a[key]);
  }
  return {planned_pairs:by.size,known_pairs:deltas.length,unknown_pairs:by.size-deltas.length,
    known_pair_delta_sum:deltas.length?sum(deltas):null,known_pair_delta_mean:deltas.length?ratio(sum(deltas),deltas.length):null,
    full_pair_delta_mean:deltas.length===by.size?ratio(sum(deltas),deltas.length):null};
}
function compareFraction(a,bps){
  if(a===null)return null;
  const x=BigInt(a.numerator)*10000n,y=BigInt(bps)*BigInt(a.denominator);
  return x<y?-1:x>y?1:0;
}
function gate(interval,bps,minimum){
  const a=compareFraction(interval.lower,bps),b=compareFraction(interval.upper,bps);
  if(a===null||b===null)return 'unresolved';
  return minimum?(a>=0?'met':b<0?'not_met':'unresolved'):(b<=0?'met':a>0?'not_met':'unresolved');
}
function savings(a,b){
  if(a===null||b===null||a===0)return null;
  return ratio(a-b,a);
}
function evaluateGates(discovery,arms,protocol,plan){
  const s=protocol.thresholds,a=arms.native,b=arms.owg;
  const recall=discovery.arms.owg.recall,recallDelta=discovery.paired_owg_minus_native.recall;
  const usableDelta=deltaBounds(a.usable_skill,b.usable_skill),wrongDelta=deltaBounds(a.wrong_action,b.wrong_action);
  const laborSavings=savings(a.human_minutes,b.human_minutes);
  const cost=b.cost_per_usable_skill_minor;
  return {minimum_teams:new Set(plan.units.map(u=>u.team_id)).size>=s.minimum_team_count?'met':'not_met',
    minimum_workflow_families:new Set(plan.units.map(u=>u.workflow_family)).size>=s.minimum_workflow_family_count?'met':'not_met',
    discovery_recall:gate(recall,s.minimum_owg_recall_bps,true),
    paired_recall_loss:gate(recallDelta,-s.maximum_recall_loss_bps,true),
    usable_skill:gate(b.usable_skill,s.minimum_owg_usable_skill_bps,true),
    paired_usable_skill_loss:gate(usableDelta,-s.maximum_usable_skill_loss_bps,true),
    paired_wrong_action_increase:gate(wrongDelta,s.maximum_wrong_action_increase_bps,false),
    labor_saving:laborSavings===null?'unresolved':compareFraction(laborSavings,s.minimum_human_minute_saving_bps)>=0?'met':'not_met',
    nonlabor_cost_per_usable_skill:cost===null?'unresolved':
      BigInt(cost.numerator)<=BigInt(s.maximum_owg_nonlabor_per_usable_skill_minor)*BigInt(cost.denominator)?'met':'not_met',
    discovery_review_coverage:discovery.all_candidates_reviewed?'met':'unresolved'};
}
export async function reportDelivery(basis,reviewPin,protocol,protocolPin,ledger,ledgerPin,confirmed){
  requireValue(confirmed===true,'Explicit local delivery comparison required.');
  await validateLedger(basis,reviewPin,protocol,protocolPin,ledger,ledgerPin);
  const discovery=await recomputeDiscovery(basis,reviewPin),plan=basis.plan;
  const records=index(ledger.delivery,r=>truthKey(r.unit_id,r.arm,r.truth_id),'delivery row');
  const opportunities=plan.units.flatMap(u=>ARMS.flatMap(arm=>u.truth.map(t=>disposition(u,t,arm,cellReview(discovery,u.unit_id,arm),
    records.get(truthKey(u.unit_id,arm,t.truth_id)),ledger.coverage.find(r=>r.unit_id===u.unit_id&&r.arm===arm)))));
  const cells=plan.units.flatMap(u=>ARMS.map(arm=>effortCell(u,arm,protocol,ledger,opportunities.filter(r=>r.unit_id===u.unit_id&&r.arm===arm))));
  const arms=Object.fromEntries(ARMS.map(a=>[a,armSummary(a,cells,ledger)]));
  const gates={...evaluateGates(discovery,arms,protocol,plan),
    delivery_inventory_coverage:cells.every(r=>r.window_closed_declared&&r.attempt_inventory_complete_declared)?'met':'unresolved'};
  const decision=Object.values(gates).includes('not_met')?'declared_criteria_not_met':
    Object.values(gates).includes('unresolved')?'additional_evidence_required':'declared_criteria_met_review_required';
  return seal(REPORT,{plan_sha256:basis.planPin,discovery_review_sha256:reviewPin,protocol_sha256:protocolPin,
    ledger_sha256:ledgerPin,currency:plan.currency,arms,opportunities,cells,gates,decision,
    paired_owg_minus_native:{usable_skill:deltaBounds(arms.native.usable_skill,arms.owg.usable_skill),
      critical_usable_skill:deltaBounds(arms.native.critical_usable_skill,arms.owg.critical_usable_skill),
      source_outcome:deltaBounds(arms.native.source_outcome,arms.owg.source_outcome),
      wrong_action:deltaBounds(arms.native.wrong_action,arms.owg.wrong_action),
      human_minutes:pairedTime(cells,'human_minutes'),nonlabor_minor_excluding_shared:pairedTime(cells,'nonlabor_minor'),
      first_usable_review_elapsed_minutes:pairedTime(cells,'earliest_usable_review_elapsed_minutes')},
    declared_relative_human_minute_saving:savings(arms.native.human_minutes,arms.owg.human_minutes),
    prospective_registration_verified:false,independent_client_invocation_verified:false,
    source_outcomes_independently_verified:false,reviewer_independence_verified:false,representativeness_verified:false,
    billing_verified:false,causal_effect_verified:false,realized_savings_verified:false,execution_authorized:false,
    deployment_authorized:false,external_sharing_authorized:false},'report_sha256');
}
