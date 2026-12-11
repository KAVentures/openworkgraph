/* Selected-run source review. No provider request; original source bytes are
 * sent only to the existing local review endpoint after explicit consent.
 */
import * as C from './implementation_delivery_skill_run_source.js';
import {makeSourceCheckpoint,verifySourceCheckpoint} from './implementation_delivery_skill_joint_improvement.js';
import {requireValue as need,integer,ident} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,fileInput,integerText} from './implementation_delivery_ui_common.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v);
const words=v=>String(v??'Unknown').replaceAll('_',' ');
function choices(n,rows){
 const old=n.value;n.replaceChildren();
 for(const [key,label] of rows){const o=node('option',label);o.value=key;n.append(o);}
 if(rows.some(x=>x[0]===old))n.value=old;
}
export function mountRunSource(host,{current,download,reviewLocal,readRun,isCurrent}){
 const root=section('owgNativeTargetRunSource','Review source evidence for explicitly selected reported runs',
  'Select a bounded, nonrepresentative set of exact retained runs. Reconcile original source-check exports and optional earlier baseline receipts against the existing local store. A reported state transition is not evidence that the agent caused it.');
 let disposed=false,busy=false,revision=0,controller=null,mapping=null,active=null,cohort=null,incomingCohort=null,incomingEvidence=null,incomingCheckpoint=null,report=null,contextRefresh=null;
 const draft=new Map(),evidence=new Map();
 const alive=()=>!disposed&&root.isConnected&&isCurrent();
 const msg=status('Retain a complete runtime snapshot first.'),snapshotPick=select([]),runPick=select([]),
  reviewer=input('','Opaque reviewer ID'),reviewPin=input('','Independent review record SHA-256',64),
  project=input('','Original source-check project ID'),idea=input('','Original source-check idea ID'),
  ideaRevision=input('1','Original idea revision',16),processPin=input('','Exact process reference object digest',64),
  baselineAge=input('1440','Maximum baseline age minutes',5),postDelay=input('60','Maximum post delay minutes',5),
  caseId=input('','Opaque case ID'),record=input('','owg:r:…',38),activity=input('','Terminal activity ID',64),
  operation=select(C.OPERATIONS.map(x=>[x,words(x)])),rowConsent=check(),add=button('Retain selected run and reviewed source record'),
  removePick=select([]),remove=button('Remove draft case'),draftHost=node('div'),
  freezeConsent=check(),freeze=button('Freeze selected run/source cohort'),cohortHost=node('div'),
  saveCohort=button('Download private selected source cohort'),restoreConsent=check(),restore=button('Restore original selected source cohort'),
  restoreCheckpointConsent=check(),restoreCheckpoint=button('Restore exact private source review checkpoint'),
  evidencePick=select([]),source=fileInput('.json,application/json'),sourcePin=input('','Independent original source export SHA-256',64),
  baseline=fileInput('.json,application/json'),baselinePin=input('','Independent original baseline SHA-256',64),
  localConsent=check(),collect=button('Review exact retained run and original source export locally'),
  importConsent=check(),importEvidence=button('Retain original independently pinned private case evidence'),
  retainedHost=node('div'),savePick=select([]),saveEvidence=button('Download private original case evidence'),
  deleteConsent=check(),deleteEvidence=button('Remove retained case evidence'),
  computeConsent=check(),compute=button('Recompute selected source outcome review'),
  reportHost=node('div'),saveReport=button('Download minimized selected source outcome review'),
  clearConsent=check(),clear=button('Clear selected source review from this tab');
 function stop(){controller?.abort();controller=null;}
 function invalidate(){revision++;report=null;contextRefresh=null;reportHost.replaceChildren();computeConsent.checked=false;}
 function clearFiles(){source.value='';sourcePin.value='';baseline.value='';baselinePin.value='';localConsent.checked=false;}
 function reset(){
  stop();invalidate();draft.clear();evidence.clear();cohort=null;incomingCohort=null;incomingEvidence=null;incomingCheckpoint=null;
  rowConsent.checked=freezeConsent.checked=restoreConsent.checked=restoreCheckpointConsent.checked=importConsent.checked=deleteConsent.checked=false;
  for(const n of [reviewer,reviewPin,project,idea,processPin,caseId,record,activity])n.value='';
  ideaRevision.value='1';baselineAge.value='1440';postDelay.value='60';
  clearFiles();cohortFile.clear();evidenceFile.clear();checkpointFile.clear();draw();
 }
 function draw(){
  if(!alive())return;
  const runs=active?C.eligibleRuns(active.snapshot):[];
  choices(runPick,runs.filter(r=>![...draft.values()].some(d=>d.run_sha256===r.reference.run_sha256))
   .map(r=>[r.reference.run_sha256,r.run_id+' / '+words(r.status)+' / '+r.started_at]));
  choices(removePick,[...draft.values()].map(r=>[r.case_id,r.case_id]));
  draftHost.replaceChildren(node('p',draft.size+' selected of '+runs.length+' eligible expected-spec runs; '+(active?.snapshot.retained_run_count??0)+' total retained runs.'),
   table(['Case','Reported run digest','Source operation'],[...draft.values()].map(r=>[r.case_id,r.run_sha256,words(r.expected_operation)])));
  cohortHost.replaceChildren(cohort?node('p','Frozen cohort: '+cohort.selected_case_count+' selected; '+cohort.unselected_eligible_run_count+
   ' eligible runs unselected. Private cohort SHA-256: '+cohort.cohort_sha256):node('p','No frozen selected-run cohort.'));
  choices(evidencePick,(cohort?.cases??[]).filter(r=>!evidence.has(r.case_id)).map(r=>[r.case_id,r.case_id]));
  choices(savePick,[...evidence.keys()].map(k=>[k,k]));
  retainedHost.replaceChildren(table(['Selected case','Review state','Private evidence pin'],
   (cohort?.cases??[]).map(r=>[r.case_id,words(evidence.get(r.case_id)?.state??'missing_evidence'),evidence.get(r.case_id)?.evidence_sha256??'Not supplied'])));
 }
 function refresh(){
  if(!alive())return;
  const p=current(),items=p.retained??[];
  choices(snapshotPick,items.map(x=>[x.snapshot_sha256,x.snapshot.deployment_id+' / '+x.snapshot.retained_run_count+' retained runs']));
  const next=items.find(x=>x.snapshot_sha256===snapshotPick.value)??null;
  if(mapping!==p.mapping||active?.snapshot_sha256!==next?.snapshot_sha256){
   mapping=p.mapping;active=next;reset();msg.textContent='Selected runtime basis changed. Previous source review cleared from this tab.';
  }
  const enabled=!!active&&!!mapping&&!busy&&!p.busy;
  const drafting=enabled&&!cohort,ready=enabled&&!!cohort;
  snapshotPick.disabled=busy||p.busy||!!cohort||draft.size>0;
  for(const n of [reviewer,reviewPin,project,idea,ideaRevision,processPin,baselineAge,postDelay,caseId,record,activity,operation,runPick])n.disabled=!drafting;
  add.disabled=!drafting||draft.size>=C.MAX_CASES||!runPick.value||!caseId.value.trim()||draft.has(caseId.value.trim())||
   !/^owg:r:[a-f0-9]{32}$/.test(record.value.trim())||!activity.value.trim()||!rowConsent.checked;
  remove.disabled=!drafting||!draft.has(removePick.value);
  freeze.disabled=!drafting||!draft.size||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!project.value.trim()||
   !idea.value.trim()||!hex(processPin.value.trim())||!freezeConsent.checked;
  restore.disabled=!drafting||!incomingCohort||!restoreConsent.checked;
  restoreCheckpoint.disabled=!drafting||draft.size>0||!incomingCheckpoint||!restoreCheckpointConsent.checked;
  saveCohort.disabled=!ready;
  for(const n of [source,sourcePin,baseline,baselinePin,evidencePick])n.disabled=!ready;
  collect.disabled=!ready||!evidencePick.value||!source.files?.[0]||!hex(sourcePin.value.trim())||
   (!!baseline.files?.[0]!==!!baselinePin.value.trim())||(!!baselinePin.value.trim()&&!hex(baselinePin.value.trim()))||!localConsent.checked;
  importEvidence.disabled=!ready||!incomingEvidence||evidence.has(incomingEvidence.case_id)||!importConsent.checked;
  saveEvidence.disabled=!ready||!evidence.has(savePick.value);
  deleteEvidence.disabled=!ready||!evidence.has(savePick.value)||!deleteConsent.checked;
  compute.disabled=!ready||!computeConsent.checked;saveReport.disabled=!ready||!report;
  clear.disabled=busy||!clearConsent.checked;contextRefresh?.();
 }
 function changed(){revision++;freezeConsent.checked=rowConsent.checked=false;refresh();}
 for(const n of [reviewer,reviewPin,project,idea,ideaRevision,processPin,baselineAge,postDelay,caseId,record,activity])n.oninput=changed;
 for(const n of [runPick,operation])n.onchange=changed;
 for(const n of [source,baseline,evidencePick])n.onchange=()=>{revision++;localConsent.checked=false;refresh();};
 for(const n of [sourcePin,baselinePin])n.oninput=()=>{revision++;localConsent.checked=false;refresh();};
 for(const n of [rowConsent,freezeConsent,restoreConsent,restoreCheckpointConsent,localConsent,importConsent,deleteConsent,computeConsent,clearConsent,removePick,savePick])n.onchange=refresh;
 snapshotPick.onchange=refresh;
 const cohortFile=pinnedFile('Original private selected source cohort',{verify:async(v,h)=>{
  need(mapping&&active,'Select the original retained runtime snapshot first.');
  const m=mapping,a=active;await C.inspectRunSourceCohort(m,m.mapping_sha256,a.snapshot,a.snapshot_sha256,v,h);
  need(mapping===m&&active===a,'Selected runtime basis changed.');
 },onLoad:v=>{incomingCohort=v;restoreConsent.checked=false;refresh();},
 onInvalidate:()=>{incomingCohort=null;restoreConsent.checked=false;refresh();}});
 const evidenceFile=pinnedFile('Original independently pinned private case evidence',{verify:async(v,h)=>{
  need(mapping&&active&&cohort,'Restore the original selected source cohort first.');
  const m=mapping,a=active,c=cohort;await C.inspectRunSourceEvidence(m,m.mapping_sha256,a.snapshot,a.snapshot_sha256,c,c.cohort_sha256,v,h);
  need(mapping===m&&active===a&&cohort===c,'Selected source review changed.');
 },onLoad:v=>{incomingEvidence=v;importConsent.checked=false;refresh();},
 onInvalidate:()=>{incomingEvidence=null;importConsent.checked=false;refresh();}});
 const checkpointFile=pinnedFile('Original independently pinned private source review checkpoint',{verify:async(v,h)=>{
  need(mapping&&active&&!cohort&&!draft.size,'Clear the existing selected source draft before restoring.');
  const m=mapping,a=active,t=revision;await verifySourceCheckpoint(m,m.mapping_sha256,a.snapshot,a.snapshot_sha256,v,h);
  need(mapping===m&&active===a&&revision===t&&!cohort&&!draft.size,'Selected source review changed.');
 },onLoad:v=>{incomingCheckpoint=v;restoreCheckpointConsent.checked=false;refresh();},
 onInvalidate:()=>{incomingCheckpoint=null;restoreCheckpointConsent.checked=false;refresh();}});
 restoreCheckpoint.onclick=()=>{
  if(restoreCheckpoint.disabled)return;
  const v=incomingCheckpoint;
  // Validation already replayed the exact checkpoint with the current
  // mapping and active snapshot. Never overwrite an existing cohort/draft.
  cohort=v.cohort;evidence.clear();
  for(const item of v.case_evidence)evidence.set(item.evidence.case_id,item.evidence);
  invalidate();checkpointFile.clear();cohortFile.clear();evidenceFile.clear();clearFiles();draw();refresh();
  msg.textContent='Original private source review checkpoint restored. Recompute the exact report before exporting. Current local associations were not refreshed.';
 };
 add.onclick=()=>{
  if(add.disabled)return;
  try{
   const c={case_id:ident(caseId.value.trim(),'case ID'),run_sha256:runPick.value,resource_ref:record.value.trim(),
    terminal_activity_id:activity.value.trim(),expected_operation:operation.value};
   need(![...draft.values()].some(r=>r.resource_ref===c.resource_ref),'Source record already selected.');
   draft.set(c.case_id,c);caseId.value=record.value=activity.value='';changed();draw();refresh();
  }catch(_){msg.textContent='Draft case refused. Use a unique case ID and distinct source record.';}
 };
 remove.onclick=()=>{if(!remove.disabled){draft.delete(removePick.value);changed();draw();refresh();}};
 function keepCohort(v){cohort=v;draft.clear();invalidate();draw();refresh();msg.textContent='Frozen selected cohort. Download it privately before reviewing cases.';}
 freeze.onclick=async()=>{
  if(freeze.disabled)return;const m=mapping,a=active,ticket=revision;
  busy=true;refresh();
  try{
   const spec={reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),source_project_id:project.value.trim(),idea_id:idea.value.trim(),
    idea_revision:integerText(ideaRevision.value,'idea revision'),process_reference_sha256:processPin.value.trim(),
    maximum_baseline_age_minutes:integerText(baselineAge.value,'baseline age'),maximum_post_delay_minutes:integerText(postDelay.value,'post delay'),cases:[...draft.values()]};
   const v=await C.freezeRunSourceCohort(m,m.mapping_sha256,a.snapshot,a.snapshot_sha256,spec,true);
   if(alive()&&ticket===revision&&freezeConsent.checked)keepCohort(v);
  }catch(_){if(alive())msg.textContent='Cohort refused. Check exact selected runs, distinct cases, source lineage and review policy.';}
  finally{busy=false;freezeConsent.checked=false;refresh();}
 };
 restore.onclick=()=>{if(!restore.disabled){keepCohort(incomingCohort);cohortFile.clear();}};
 saveCohort.onclick=()=>{if(!saveCohort.disabled)downloadJson(download,'owg-PRIVATE-run-source-cohort.json',cohort);};
 function retain(v){need(!evidence.has(v.case_id),'Remove and retain the original separately before replacing.');evidence.set(v.case_id,v);invalidate();draw();refresh();}
 collect.onclick=async()=>{
  if(collect.disabled)return;const m=mapping,a=active,c=cohort,ticket=revision;
  const sf=source.files[0],bf=baseline.files?.[0]??null,sh=sourcePin.value.trim(),bh=baselinePin.value.trim(),id=evidencePick.value;
  const abort=new AbortController();controller=abort;busy=true;refresh();
  const valid=()=>alive()&&ticket===revision&&!abort.signal.aborted&&localConsent.checked&&!current().busy;
  try{
   const spec={case_id:id,source_json:await C.readOriginalSourceFile(sf),source_sha256:sh,
    baseline_json:bf?await C.readOriginalSourceFile(bf):null,baseline_sha256:bf?bh:null};
   const v=await C.collectRunSourceEvidence(m,m.mapping_sha256,a.snapshot,a.snapshot_sha256,c,c.cohort_sha256,spec,
    (...args)=>{need(valid(),'Review cancelled.');return reviewLocal(...args,abort.signal);},
    row=>{need(valid(),'Review cancelled.');return readRun(row,abort.signal);},true);
   if(valid()){retain(v);clearFiles();msg.textContent='Retained exact selected case evidence. State: '+words(v.state)+'. Download privately.';}
  }catch(_){if(alive())msg.textContent='Local review refused or changed. Check original source and baseline pins and current retained run/project lineage. No partial case retained.';}
  finally{if(controller===abort)controller=null;busy=false;localConsent.checked=false;refresh();}
 };
 importEvidence.onclick=()=>{if(!importEvidence.disabled){retain(incomingEvidence);evidenceFile.clear();msg.textContent='Original case evidence restored offline; current local association was not refreshed.';}};
 saveEvidence.onclick=()=>{if(!saveEvidence.disabled)downloadJson(download,'owg-PRIVATE-run-source-case.json',evidence.get(savePick.value));};
 deleteEvidence.onclick=()=>{if(!deleteEvidence.disabled){evidence.delete(savePick.value);invalidate();deleteConsent.checked=false;draw();refresh();}};
 function mountSourceImprovement(host,v){
  const group=box('Prepare selected source findings for external AI review'),reviewer=input('','Opaque source improvement reviewer label',96),
   reviewPin=input('','Independent source improvement review SHA-256',64),at=node('input'),
   focus=select(C.IMPROVEMENT_FOCUS.map(k=>[k,words(k)])),confirm=check(),
   make=button('Freeze minimized source improvement context'),save=button('Download source improvement context'),
   checkpointConsent=check(),checkpointButton=button('Freeze private source review checkpoint'),checkpointSave=button('Download private source review checkpoint'),
   note=status('Keep the original source evidence private and use the existing reviewed proposal workflow.');
  at.type='datetime-local';at.step='60';at.value=new Date(mapping.declared_review_minute*60000).toISOString().slice(0,16);
  let context=null,generation=0,working=false,checkpoint=null;
  const valid=()=>alive()&&report===v&&group.isConnected&&!current().busy&&!busy;
  function sync(){
   const ready=valid()&&!working;
   make.disabled=!ready||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!at.value||!confirm.checked;
   save.disabled=!ready||!context;
   checkpointButton.disabled=!ready||!checkpointConsent.checked;checkpointSave.disabled=!ready||!checkpoint;
  }
  function edit(){generation++;context=null;confirm.checked=false;sync();}
  function declaredMinute(){
   need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(at.value),'Exact UTC minute required.');
   const ms=Date.parse(at.value+'Z');need(Number.isFinite(ms)&&new Date(ms).toISOString().slice(0,16)===at.value,'Invalid declared UTC minute.');
   return ms/60000;
  }
  function originalArgs(){return [mapping,mapping.mapping_sha256,active.snapshot,active.snapshot_sha256,cohort,cohort.cohort_sha256,
   [...evidence.values()].map(e=>({evidence:e,evidence_sha256:e.evidence_sha256})),v,v.report_sha256];}
  reviewer.oninput=reviewPin.oninput=at.oninput=focus.onchange=edit;confirm.onchange=checkpointConsent.onchange=sync;
  checkpointButton.onclick=async()=>{
   if(checkpointButton.disabled)return;const rev=revision;working=true;checkpoint=null;sync();
   try{const out=await makeSourceCheckpoint(...originalArgs(),true);
    if(!valid()||revision!==rev||!checkpointConsent.checked)return;
    checkpoint=out;note.textContent='Private source checkpoint SHA-256: '+out.checkpoint_sha256+'. Contains original private source evidence; retain locally.';
   }catch(_){if(valid()&&revision===rev)note.textContent='Private source checkpoint refused; verify original case evidence and size budget.';}
   finally{working=false;checkpointConsent.checked=false;sync();}
  };
  checkpointSave.onclick=()=>{if(!checkpointSave.disabled&&valid())downloadJson(download,'owg-PRIVATE-source-review-checkpoint.json',checkpoint);};
  make.onclick=async()=>{
   if(make.disabled)return;
   const t=generation,rev=revision;working=true;context=null;sync();
   try{
    const out=await C.makeRunSourceImprovement(...originalArgs(),{reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),
     declared_review_minute:declaredMinute(),focus:focus.value},true);
    if(!valid()||generation!==t||revision!==rev||!confirm.checked)return;
    context=out;note.textContent='Selected source context SHA-256: '+out.feedback_sha256+'. Inspect locally and retain the independent pin.';
   }catch(_){if(valid()&&generation===t)note.textContent='Source improvement context refused; check exact retained case evidence and review declaration.';}
   finally{working=false;confirm.checked=false;sync();}
  };
  save.onclick=()=>{if(!save.disabled&&valid())downloadJson(download,'owg-selected-run-source-improvement-context.json',context);};
  const restore=pinnedFile('Revalidate selected source improvement context',{
   verify:async(out,h)=>{need(valid(),'Source review changed.');const rev=revision;await C.verifyRunSourceImprovement(...originalArgs(),out,h);
    need(valid()&&rev===revision,'Source evidence changed.');},
   onLoad:out=>{if(valid())note.textContent='Original source improvement context matches: '+out.feedback_sha256;},
   onInvalidate:()=>{}
  });
  group.append(node('p','This companion keeps the full selected denominator, source-state partitions and reported status/outcome distinctions. It omits original case, record and deployment identifiers.'),
   field('Reviewed source investigation focus',focus),field('Opaque source improvement reviewer label',reviewer),
   field('Independent source improvement review SHA-256',reviewPin),field('Declared source improvement UTC minute',at),
   field('I explicitly prepare minimized source context only; sharing and workflow changes are separate.',confirm),make,note,save,restore.host,
   field('I explicitly retain a private checkpoint containing original source evidence for exact local reuse.',checkpointConsent),checkpointButton,checkpointSave);
  host.append(group);contextRefresh=sync;sync();
 }
 compute.onclick=async()=>{
  if(compute.disabled)return;const m=mapping,a=active,c=cohort,ticket=revision;
  busy=true;refresh();
  try{
   const v=await C.makeRunSourceReport(m,m.mapping_sha256,a.snapshot,a.snapshot_sha256,c,c.cohort_sha256,
    [...evidence.values()].map(e=>({evidence:e,evidence_sha256:e.evidence_sha256})),true);
   if(!alive()||ticket!==revision||!computeConsent.checked)return;
   report=v;reportHost.replaceChildren(node('p',v.reported_transition_count+' / '+v.selected_case_count+
    ' selected cases have reported transitions bracketing the reported run. '+v.unselected_eligible_run_count+' eligible runs were not selected.'),
    table(['Source evidence state','Selected cases'],Object.entries(v.state_counts).map(([k,n])=>[words(k),n])),
    table(['Case','Reported run status','Reported outcome flag','Source evidence state'],v.rows.map(r=>[r.case_id,words(r.reported_run_status),words(r.reported_run_outcome_flag),words(r.state)])),
    node('p','No population estimate or causal attribution. Reported run success and source evidence remain separate.'));
   mountSourceImprovement(reportHost,v);
   msg.textContent='Selected source outcome review SHA-256: '+v.report_sha256;
  }catch(_){if(alive())msg.textContent='Source report refused. Check exact original cohort and retained evidence.';}
  finally{busy=false;computeConsent.checked=false;refresh();}
 };
 saveReport.onclick=()=>{if(!saveReport.disabled)downloadJson(download,'owg-selected-run-source-review.json',report);};
 clear.onclick=()=>{if(!clear.disabled){reset();clearConsent.checked=false;refresh();msg.textContent='Selected source review cleared. Downloaded private originals are unaffected.';}};
 const draftBox=box('Explicitly review and freeze a nonrepresentative source cohort');
 draftBox.append(field('Reviewed source cohort reviewer ID',reviewer),field('Independent reviewed cohort record SHA-256',reviewPin),
  field('Original source-check project ID',project),field('Original source-check idea ID',idea),field('Exact original idea revision',ideaRevision),
  field('Exact canonical process reference SHA-256',processPin),field('Maximum earlier baseline age (minutes)',baselineAge),
  field('Maximum post-finish observation delay (minutes)',postDelay),field('Exact expected-spec reported run',runPick),
  field('Opaque case ID',caseId),field('Exact observed source reference',record),field('Confirmed terminal activity ID',activity),field('Expected source operation',operation),
  field('I explicitly associate this reported run and distinct source record for review.',rowConsent),add,field('Draft case to remove',removePick),remove,draftHost,
  field('I explicitly freeze the selected nonrepresentative source cohort and timing policy.',freezeConsent),freeze);
 root.append(field('Original retained runtime snapshot for source review',snapshotPick),draftBox,cohortFile.host,
  field('I explicitly retain the original independently pinned selected cohort.',restoreConsent),restore,checkpointFile.host,
  field('I explicitly restore this private original checkpoint without refreshing current source associations.',restoreCheckpointConsent),restoreCheckpoint,cohortHost,saveCohort,
  field('Frozen case to review',evidencePick),field('Original source-check export JSON (private)',source),field('Independent original source-check file SHA-256',sourcePin),
  field('Optional original earlier source-state receipt JSON (private)',baseline),field('Independent original earlier receipt SHA-256',baselinePin),
  field('I explicitly send the exact source-check export bytes only to the existing same-origin local retained-export review endpoint and read the exact retained run. No provider read or business write.',localConsent),collect,
  evidenceFile.host,field('I explicitly restore original private evidence without refreshing current local associations.',importConsent),importEvidence,
  retainedHost,field('Retained private case evidence',savePick),saveEvidence,field('I retained any needed original and explicitly remove this case evidence.',deleteConsent),deleteEvidence,
  field('I explicitly reconcile all frozen cases including missing evidence.',computeConsent),compute,msg,reportHost,saveReport,
  field('I downloaded any needed private originals and explicitly clear this source review.',clearConsent),clear);
 host.append(root);refresh();draw();refresh();
 return {refresh,clear(){disposed=true;revision++;stop();draft.clear();evidence.clear();cohort=null;root.replaceChildren();}};
}
