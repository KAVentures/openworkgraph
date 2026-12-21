/* Main private prospective implementation study coordinator. */
import * as study from './implementation_delivery_study.js';
import * as execution from './implementation_delivery_execution.js';
import * as operator from './implementation_delivery_operator.js';
import * as session from './implementation_delivery_session.js';
import * as enrollment from './implementation_delivery_ui_enrollment.js';
import * as ledger from './implementation_delivery_ui_ledger.js';
import {node,button,field,select,input,check,status,section,box,table,list,opaqueError,downloadJson,pinnedFile,
  rateLabel,showNumber,utcLabel} from './implementation_delivery_ui_common.js';

export function renderDiscoveryReport(host,report){
  host.replaceChildren();
  if(!report)return;
  host.append(node('h4','Independent discovery evaluation'),
    node('p','Counts describe the selected private reference inventory, not all opportunities in the company. Duplicate matches are not additional true discoveries.'),
    table(['Metric','Native AI','OWG-augmented AI'],[
      ['Opportunity recall',rateLabel(report.arms.native.recall),rateLabel(report.arms.owg.recall)],
      ['Critical opportunity recall',rateLabel(report.arms.native.critical_recall),rateLabel(report.arms.owg.critical_recall)],
      ['Unique precision',rateLabel(report.arms.native.unique_precision),rateLabel(report.arms.owg.unique_precision)],
      ['Completed paired units',report.arms.native.completed_units,report.arms.owg.completed_units],
      ['Fully reviewed units',report.arms.native.fully_reviewed_units,report.arms.owg.fully_reviewed_units],
      ['Returned candidates',report.arms.native.returned_candidate_count,report.arms.owg.returned_candidate_count],
      ['Duplicate matches',report.arms.native.duplicate_matches,report.arms.owg.duplicate_matches],
      ['Unsupported candidates',report.arms.native.unsupported,report.arms.owg.unsupported],
      ['Out of scope',report.arms.native.out_of_scope,report.arms.owg.out_of_scope],
      ['Unresolved candidates',report.arms.native.unresolved_candidate_count,report.arms.owg.unresolved_candidate_count]
    ]));
  const summary=table(['Unit','Arm','Disposition','Recall','Unique precision','Missed truth','Possibly missed truth'],
    report.rows.map(r=>[r.unit_id,r.arm,r.status,rateLabel(r.recall),rateLabel(r.unique_precision),
      r.missed_truth_ids.join(', ')||'None established',r.possibly_missed_truth_ids.join(', ')||'None']));
  host.append(summary,node('p','Paired OWG-minus-native recall bounds: '+rateLabel(report.paired_owg_minus_native.recall)+
    '; critical recall bounds: '+rateLabel(report.paired_owg_minus_native.critical_recall)+'.'));
  const detail=box('Private reviewed candidate lineage'),chooser=select(report.rows.map((r,i)=>[i,r.unit_id+' / '+r.arm]),0),result=node('div');
  function draw(){
    const row=report.rows[Number(chooser.value)];result.replaceChildren();
    if(!row)return;
    result.append(table(['Candidate','Matched reference','Exact candidate artifact'],row.matched_candidates.map(r=>[r.candidate_id,r.truth_id,r.output_sha256])));
    if(row.unresolved_candidate_ids.length)result.append(node('p','Unresolved candidate IDs: '+row.unresolved_candidate_ids.join(', ')));
  }
  chooser.onchange=draw;detail.append(field('Unit and arm',chooser),result);draw();host.append(detail);
}

export function mountStudyCoordinator(host,{download}){
  const panel=section('owgStudyCoordinator','Study coordinator: compare native AI with OWG-augmented AI',
    'Create a prospective paired study across consenting teams. The coordinator retains private reference truth and the blinded mapping. Never provide this private state to a discovery operator or external AI.');
  const controls=node('fieldset'),progress=node('div'),stages=node('div'),message=status('Create or restore a private prospective study.'),
    checkpointBox=box('Private coordinator checkpoint'),saveCheckpoint=button('Download private checkpoint'),
    confirmCheckpoint=check(),clear=button('Clear coordinator from browser memory'),clearConfirm=check();
  let state=null,derived=null,busy=false,generation=0,enrollDraft=enrollment.newStudyDraft(),
    protocolDraft=null,ledgerDraft=null,ledgerContext=null,ledgerDirty=false,stageOpen=new Set();
  function currentPin(){return derived?.discovery_review?.review_sha256&&state?.protocol_pin?
    derived.discovery_review.review_sha256+'|'+state.protocol_pin:null;}
  function captureOpen(){
    stageOpen=new Set([...stages.querySelectorAll('details')].filter(n=>n.open).map(n=>n.id));
  }
  function openSection(id,title,description,stage){
    const detail=section(id,title,description);
    detail.open=stageOpen.has(id)||derived?.stage===stage||!state&&stage==='enrollment';
    stages.append(detail);return detail;
  }
  function refresh(){
    controls.disabled=busy;
    saveCheckpoint.disabled=busy||!state||!confirmCheckpoint.checked;
    clear.disabled=busy||!state||!clearConfirm.checked;
  }
  function resetDrafts(){
    protocolDraft=state?.protocol?enrollment.protocolDraftFromFrozen(state.protocol):
      state?execution.protocolTemplate(state.plan,Math.floor(Date.now()/60000),7*24*60):null;
    ledgerContext=currentPin();
    ledgerDraft=derived?.discovery_review?ledger.draftFromLedger(state.plan,derived.discovery_review,state.ledger):null;
    ledgerDirty=false;
  }
  async function mutate(fn,success){
    study.requireValue(!busy,'Another coordinator operation is in progress.');
    const ticket=++generation;busy=true;refresh();
    try{
      const next=await fn(state);
      const result=next===null?null:await session.derive(next);
      study.requireValue(ticket===generation,'Coordinator changed during validation.');
      captureOpen();
      const oldPlan=state?.plan_pin,oldProtocol=state?.protocol_pin,oldLedger=state?.ledger_pin,oldContext=currentPin();
      state=next;derived=result;
      if(oldPlan!==state?.plan_pin||oldProtocol!==state?.protocol_pin)resetDrafts();
      else if(oldContext!==currentPin()||oldLedger!==state?.ledger_pin){
        ledgerContext=currentPin();ledgerDraft=derived?.discovery_review?ledger.draftFromLedger(state.plan,derived.discovery_review,state.ledger):null;
        ledgerDirty=false;
      }
      confirmCheckpoint.checked=false;clearConfirm.checked=false;
      message.textContent=success;render();
      return state;
    }finally{busy=false;refresh();}
  }
  async function safe(fn){
    try{await fn();}catch(e){message.textContent=opaqueError(e);}
  }
  function privateDownload(name,value){downloadJson(download,name,value);}
  function renderProgress(){
    progress.replaceChildren();
    if(!state)return;
    const counts=state.plan.units.reduce((n,u)=>n+u.truth.length,0);
    progress.append(node('p','Current stage: '+derived.stage.replaceAll('_',' ')),
      table(['Frozen scope','Value'],[['Study',state.plan.study_id],['Paired units',state.plan.units.length],
        ['Reference opportunities',counts],['Teams',new Set(state.plan.units.map(u=>u.team_id)).size],
        ['Workflow families',new Set(state.plan.units.map(u=>u.workflow_family)).size],
        ['Arm returns',state.returns.length+' / '+(state.plan.units.length*2)],
        ['Independent discovery review',state.grade_return?'Retained':'Not yet reconciled'],
        ['Delivery ledger',state.ledger?'Retained':'Not yet frozen']]));
  }
  function enrollmentStage(){
    const stage=openSection('owgStudyEnrollment','1. Freeze private cohort and reference opportunities',
      'The native and OWG arms use the same frozen AI model, documentation, source state, task and connector scope. Use different assigned operators and independent reviewer materials.','enrollment');
    if(state){
      const exportPlan=button('Download frozen private study plan');exportPlan.onclick=()=>privateDownload('owg-private-study-plan.json',state.plan);
      stage.append(node('p','Retained plan SHA-256: '+state.plan_pin),exportPlan);
    }
    const replace=check(),loaded=pinnedFile('Restore separately retained study plan',{
      verify:study.validateStudy,onLoad:async(value,p)=>{
        study.requireValue(!state||replace.checked,'Confirm replacing existing private coordinator state.');
        await mutate(()=>session.begin(value,p),'Exact frozen study restored. Load its measurement protocol.');
        enrollDraft=enrollment.studyDraftFromPlan(value);render();
      }});
    if(state)stage.append(field('Replace current study and every downstream artifact on import.',replace));
    stage.append(loaded.host);
    const editor=section('owgStudyEnrollmentEditor',state?'Create a replacement study':'Create a prospective study');
    editor.open=!state;
    enrollment.mountStudyEnrollment(editor,{draft:enrollDraft,existing:!!state,onFreeze:async(value,p,allow)=>{
      study.requireValue(!state||allow,'Replacing study requires explicit confirmation.');
      await mutate(()=>session.begin(value,p),'Study frozen. Retain the plan digest independently and freeze the measurement protocol.');
      enrollDraft=enrollment.studyDraftFromPlan(value);render();
    }});
    stage.append(editor);
  }
  function protocolStage(){
    if(!state)return;
    const stage=openSection('owgStudyProtocol','2. Freeze measurement protocol',
      'Set equal observation windows for each pair and declare the quality, labor and cost thresholds before evaluating the outcomes.','protocol');
    if(state.protocol){
      const exportProtocol=button('Download frozen protocol');
      exportProtocol.onclick=()=>privateDownload('owg-study-measurement-protocol.json',state.protocol);
      stage.append(node('p','Retained protocol SHA-256: '+state.protocol_pin),exportProtocol);
    }
    const replace=check();
    if(state.protocol)stage.append(field('Replace current protocol and clear all downstream evidence.',replace));
    const loaded=pinnedFile('Restore existing measurement protocol',{
      verify:(v,p)=>execution.validateProtocol(state.plan,state.plan_pin,v,p),
      onLoad:(v,p)=>mutate(s=>session.setProtocol(s,v,p,replace.checked),'Exact measurement protocol loaded.')});
    stage.append(loaded.host);
    const editor=section('owgStudyProtocolEditor',state.protocol?'Create a replacement protocol':'Set prospective measurement criteria');
    editor.open=!state.protocol;
    enrollment.mountStudyProtocol(editor,{plan:state.plan,planPin:state.plan_pin,draft:protocolDraft,
      existing:!!state.protocol,onFreeze:(v,p,allow)=>mutate(s=>session.setProtocol(s,v,p,allow),'Protocol frozen; prepare the individual work orders.')});
    stage.append(editor);
  }
  function discoveryStage(){
    if(!state?.protocol)return;
    const stage=openSection('owgStudyDiscovery','3. Distribute exact arm work orders and collect returns',
      'Download only the selected arm order for its assigned operator. Provide approved original source and task files independently. Do not send the private reference roster, paired operator identities or reviewer key.','discovery');
    const orders=box('Individual operator assignment'),cells=state.plan.units.flatMap(u=>study.ARMS.map(arm=>({u,arm}))),
      chooser=select(cells.map((r,i)=>[i,r.u.unit_id+' / '+r.arm+' / '+r.u.operators[r.arm]]),0),
      orderConfirm=check(),make=button('Download only this arm work order'),orderMessage=status('Choose one assigned arm.');
    make.disabled=true;orderConfirm.onchange=()=>{make.disabled=!orderConfirm.checked;};
    chooser.onchange=()=>{orderConfirm.checked=false;make.disabled=true;orderMessage.textContent='Selection changed; confirm this arm.';};
    make.onclick=()=>safe(async()=>{
      if(make.disabled)return;
      const selected=cells[Number(chooser.value)],s=state,ticket=generation;
      const order=await operator.makeWorkOrder(s.plan,s.plan_pin,s.protocol,s.protocol_pin,selected.u.unit_id,selected.arm,true);
      if(state!==s||ticket!==generation)return;
      privateDownload('owg-discovery-work-order.json',order);orderMessage.textContent='Retain and communicate this exact order pin independently: '+order.order_sha256;
      orderConfirm.checked=false;make.disabled=true;
    });
    orders.append(field('Assigned unit and arm',chooser),field('I will share this arm-specific order only with its authorized operator.',orderConfirm),make,orderMessage);
    stage.append(orders);
    const replace=check(),clearReview=check();
    stage.append(field('Replace an already retained return for the same arm.',replace),
      field('If a blind packet exists, explicitly clear its grades, private mapping and delivery report when the returned population changes.',clearReview));
    const imported=pinnedFile('Import one arm return bundle',{
      verify:async(v,p)=>{
        study.requireValue(v.return_sha256===p,'Returned bundle differs from independent return pin.');
        await operator.verifyWorkReturn(v.work_order,v.order_sha256,v.work_return,p);
      },
      onLoad:(v,p)=>mutate(s=>session.setReturn(s,v,p,{replace:replace.checked,clearReview:clearReview.checked}),'Arm return reconciled against the exact frozen work order.')});
    stage.append(imported.host);
    const coverage=box('Every planned arm remains visible');
    const rows=cells.map(r=>{
      const returned=state.returns.find(x=>x.work_order.unit_id===r.u.unit_id&&x.work_order.arm===r.arm);
      return [r.u.unit_id,r.arm,returned?.work_return.observation.status||'not reported',
        returned?.work_return.observation.candidates?.length??'Unknown',returned?.return_sha256||'No return'];
    });
    coverage.append(table(['Unit','Arm','Disposition','Candidates','Return pin'],rows));
    if(state.returns.length){
      const choice=select(state.returns.map((r,i)=>[i,r.work_order.unit_id+' / '+r.work_order.arm]),0),
        removeConfirm=check(),remove=button('Remove selected mistaken return');
      remove.disabled=true;removeConfirm.onchange=()=>{remove.disabled=!removeConfirm.checked;};
      remove.onclick=()=>safe(async()=>{
        if(remove.disabled)return;
        const row=state.returns[Number(choice.value)];
        await mutate(s=>session.removeReturn(s,row.work_order.unit_id,row.work_order.arm,clearReview.checked),
          'Arm return removed from the local study; the planned denominator was retained.');
      });
      coverage.append(field('Retained return',choice),field('Remove only a mistaken local return; the enrolled arm remains.',removeConfirm),remove);
    }
    stage.append(coverage);
  }
  function reviewStage(){
    if(!state?.protocol)return;
    const stage=openSection('owgStudyBlindReview','4. Prepare and reconcile independent blinded discovery review',
      'The reviewer packet contains private reference opportunities and candidate descriptions but no arm mapping. Keep the separately downloaded private key with the coordinator. Do not share it with reviewers or AI authors.','blind_review');
    const confirm=check(),make=button(state.blind_packet?'Replace blind packet and clear existing grades':'Generate blinded reviewer packet and private mapping');
    make.disabled=true;confirm.onchange=()=>{make.disabled=!confirm.checked;};
    make.onclick=()=>safe(()=>mutate(s=>session.generateBlind(s,true),'Blinded reviewer packet and private key prepared. Download them separately; keep the key private.'));
    stage.append(node('p',state.returns.length+' of '+(state.plan.units.length*2)+' arm returns retained. Missing arms remain unknown in the frozen denominator.'),
      field('I freeze this exact returned candidate population for independent review. Replacing a packet clears prior grades and delivery results.',confirm),make);
    if(state.blind_packet){
      const packet=button('Download independent reviewer packet'),key=button('Download PRIVATE mapping (coordinator only)');
      packet.onclick=()=>privateDownload('owg-independent-review-packet.json',state.blind_packet);
      const keyConfirm=check();key.disabled=true;keyConfirm.onchange=()=>{key.disabled=!keyConfirm.checked;};
      key.onclick=()=>{if(!key.disabled)privateDownload('owg-PRIVATE-blind-mapping.json',state.private_key);};
      stage.append(node('p','Reviewer packet pin: '+state.blind_packet_pin),packet,
        node('p','Private mapping pin: '+state.private_key_pin),
        field('I will retain the private mapping locally and never send it to the independent reviewer.',keyConfirm),key);
    }
    const restoreBox=box('Restore an existing blinded packet and separately retained mapping');
    let originalPacket=null,packetPin=null,privateKey=null,keyPin=null;
    const restoreConfirm=check(),apply=button('Reconcile original reviewer packet and private mapping');
    function restoreControls(){apply.disabled=!originalPacket||!privateKey||!restoreConfirm.checked;}
    const packetInput=pinnedFile('Existing reviewer packet',{
      verify:operator.inspectBlindPacket,onLoad:(v,p)=>{originalPacket=v;packetPin=p;restoreControls();},
      onInvalidate:()=>{originalPacket=null;packetPin=null;restoreControls();}});
    const keyInput=pinnedFile('PRIVATE coordinator mapping',{
      verify:(v,p)=>study.verify(v,p,study.KEY,'key_sha256'),onLoad:(v,p)=>{privateKey=v;keyPin=p;restoreControls();},
      onInvalidate:()=>{privateKey=null;keyPin=null;restoreControls();}});
    restoreConfirm.onchange=restoreControls;
    apply.onclick=()=>safe(()=>{
      if(apply.disabled)return;
      return mutate(s=>session.setBlind(s,originalPacket,packetPin,privateKey,keyPin,true),'Original blinded reviewer population reconciled.');
    });
    restoreBox.append(packetInput.host,keyInput.host,field('Restore this exact reviewer population and clear incompatible prior grades.',restoreConfirm),apply);restoreControls();
    stage.append(restoreBox);
    if(state.blind_packet){
      const gradeReplace=check();
      if(state.grade_return)stage.append(field('Replace independent grades and invalidate the delivery ledger.',gradeReplace));
      const grades=pinnedFile('Independent grade return',{
        verify:(v,p)=>operator.verifyGradeReturn(state.blind_packet,state.blind_packet_pin,v,p),
        onLoad:(v,p)=>mutate(s=>session.setGrades(s,v,p,gradeReplace.checked),'Independent discovery review reconciled against the original exact candidates.')});
      stage.append(grades.host);
    }
    if(derived.discovery_review){
      const out=node('div'),save=button('Download PRIVATE discovery evaluation');
      renderDiscoveryReport(out,derived.discovery_review);
      save.onclick=()=>privateDownload('owg-private-discovery-evaluation.json',derived.discovery_review);
      stage.append(out,save);
    }
  }
  function deliveryStage(){
    if(!derived?.discovery_review)return;
    const stage=openSection('owgStudyDelivery','5. Measure skill delivery, source outcomes and implementation labor',
      'Use existing reviewed portfolio opportunities, shadow skill packages, actual external-client setup/invocation records and independent source checks. Enter retained references only; no business system is contacted.','delivery');
    if(ledgerContext!==currentPin()||!ledgerDraft){
      ledgerContext=currentPin();ledgerDraft=ledger.draftFromLedger(state.plan,derived.discovery_review,state.ledger);ledgerDirty=false;
    }
    const retained=box('Restore frozen implementation ledger or validate a saved draft JSON');
    const replace=check();
    if(state.ledger)retained.append(field('Replace previous ledger and its result.',replace));
    const imported=pinnedFile('Existing frozen implementation ledger',{
      verify:(v,p)=>execution.validateLedger(derived.basis,derived.discovery_review.review_sha256,state.protocol,state.protocol_pin,v,p),
      onLoad:(v,p)=>mutate(s=>session.setLedger(s,v,p,replace.checked),'Frozen implementation ledger restored and report recomputed.')});
    retained.append(imported.host);
    const file=node('input');file.type='file';file.accept='.json,application/json';
    const confirm=check(),load=button('Validate saved draft and calculate report');
    function draftControls(){load.disabled=!file.files?.[0]||!confirm.checked||(!!state.ledger&&!replace.checked);}
    file.onchange=()=>{confirm.checked=false;draftControls();};confirm.onchange=replace.onchange=draftControls;
    load.onclick=()=>safe(async()=>{
      if(load.disabled)return;
      const selected=file.files[0],expected=state,ticket=generation;
      const spec=await operator.readJsonFile(selected);
      study.requireValue(expected===state&&ticket===generation&&selected===file.files?.[0],'Draft selection changed during read.');
      await mutate(s=>session.freezeLedgerSpec(s,spec,replace.checked),'Saved draft validated and report recomputed.');
    });
    retained.append(field('Saved local ledger draft JSON',file),field('Validate this exact draft instead of the current unsaved editor values.',confirm),load);
    draftControls();stage.append(retained);
    const dirtyMessage=status(ledgerDirty?'Unsaved draft edits are not part of the retained report.':'The editor is local; freeze to calculate a new report.');
    ledger.mountStudyLedger(stage,{plan:state.plan,protocol:state.protocol,review:derived.discovery_review,basis:derived.basis,draft:ledgerDraft,
      existing:!!state.ledger,download,onChanged:()=>{
        ledgerDirty=true;dirtyMessage.textContent='Unsaved draft edits are not part of the retained report or coordinator checkpoint.';
      },
      onFreeze:(spec,allowed)=>mutate(s=>session.freezeLedgerSpec(s,spec,allowed),'Implementation ledger frozen. Report recomputed against original discovery and delivery inputs.')});
    stage.append(dirtyMessage);
  }
  function reportStage(){
    if(!derived?.delivery_report)return;
    const stage=openSection('owgStudyResults','6. Review retained end-to-end implementation comparison',
      'This is the last frozen study report. A newly edited local draft is not represented until validated and frozen. No causal benefit, actual customer ROI, or permission to deploy follows from these results.','report');
    stage.append(node('p','Report pin: '+derived.delivery_report.report_sha256),
      node('p','Ledger pin: '+state.ledger_pin));
    const output=node('div');ledger.renderDeliveryReport(output,derived.delivery_report);stage.append(output);
    const saveReport=button('Download PRIVATE implementation comparison'),saveLedger=button('Download frozen implementation ledger');
    saveReport.onclick=()=>privateDownload('owg-private-implementation-comparison.json',derived.delivery_report);
    saveLedger.onclick=()=>privateDownload('owg-frozen-implementation-ledger.json',state.ledger);
    stage.append(saveReport,saveLedger);
  }
  function render(){
    stages.replaceChildren();renderProgress();enrollmentStage();protocolStage();discoveryStage();reviewStage();deliveryStage();reportStage();refresh();
  }
  const restoreConfirm=check(),restoreInput=pinnedFile('Restore exact private coordinator checkpoint',{
    verify:(v,p)=>session.restore(v,p,true),
    onLoad:async(v,p)=>{
      study.requireValue(restoreConfirm.checked,'Confirm restoring private coordinator state.');
      const restored=await session.restore(v,p,true);
      await mutate(()=>restored.state,'Private checkpoint revalidated; no execution approval restored.');
      enrollDraft=enrollment.studyDraftFromPlan(state.plan);resetDrafts();render();
    }});
  confirmCheckpoint.onchange=clearConfirm.onchange=refresh;
  saveCheckpoint.onclick=()=>safe(async()=>{
    if(saveCheckpoint.disabled)return;
    const s=state,ticket=generation;const value=await session.checkpoint(s,true);
    study.requireValue(s===state&&ticket===generation,'Study changed during checkpoint export.');
    privateDownload('owg-PRIVATE-implementation-study-checkpoint.json',value);
    message.textContent='Private checkpoint exported. Retain its exact pin independently: '+value.checkpoint_sha256+
      (ledgerDirty?'. Unsaved delivery draft edits are not in this checkpoint.':'');
    confirmCheckpoint.checked=false;refresh();
  });
  clear.onclick=()=>safe(async()=>{
    if(clear.disabled)return;
    await mutate(()=>null,'Private coordinator state cleared from browser memory. Exported files remain under your control.');
    enrollDraft=enrollment.newStudyDraft();resetDrafts();render();
  });
  checkpointBox.append(node('p','A private checkpoint includes reference truth, operator assignments, returned candidate descriptions and private blind mapping. Do not share it externally or use it as an approval. Unsaved editor changes are not included.'),
    field('I explicitly want to retain the private frozen coordinator state locally.',confirmCheckpoint),saveCheckpoint,
    field('I explicitly want to replace the current coordinator state when restoring.',restoreConfirm),restoreInput.host,
    field('I intend to clear the private state in this tab, including unsaved edits.',clearConfirm),clear);
  controls.append(checkpointBox,progress,stages);
  panel.append(controls,message);host.append(panel);render();
  return {clear:()=>{generation++;state=null;derived=null;enrollDraft=enrollment.newStudyDraft();resetDrafts();render();}};
}
