/* Independent source evidence custody; no provider calls or grade mutations. */
import * as source from './implementation_delivery_source_inspection.js';
import {inspectPacket} from './implementation_delivery_acceptance.js';
import {node,button,field,select,input,check,status,box,fileInput,table,downloadJson,pinnedFile} from './implementation_delivery_ui_common.js';

const SOURCE_STATUS={
  reported_expected_operation:'Expected provider operation reported in the retained source check',
  operation_not_established:'Expected provider operation not established',
  retained_reference_needs_review:'Retained local reference needs review'
};
const BASELINE_STATUS={
  not_supplied:'Frozen baseline not supplied',
  source_state_unavailable:'Frozen baseline source state unavailable',
  different_record_or_source_type:'Baseline is for a different record or source type',
  no_verified_post_state:'No reported expected post state to compare',
  baseline_not_earlier:'Baseline timestamp is not earlier than the reported post-state read',
  baseline_already_expected:'Earlier reported baseline was already in the expected state',
  distinct_earlier_nonexpected_state:'Earlier reported baseline was in a different state'
};
function chooseFile(label){
  const control=fileInput('.json,application/json');
  return {control,host:field(label,control)};
}
function render(host,r){
  host.replaceChildren();
  host.append(node('h3',SOURCE_STATUS[r.source_evidence_status]),
    node('p','Exact retained source check matches the declared case and the existing acceptance item. This is a structural check of independently retained artifacts, not a fresh provider read or an independently authenticated report.'),
    table(['Source evidence dimension','Retained result'],[
      ['Operation',r.operation],
      ['Historical operation reported verified',r.historical_operation_reported_verified?'Yes':'Not established'],
      ['Local reference needs review',r.retained_reference_needs_review?'Yes':'No flag in retained review'],
      ['Declared run reconciliation',r.run_reconciliation_status],
      ['Frozen baseline',BASELINE_STATUS[r.baseline_comparison]],
      ['Full declared cohort cases',r.cohort_case_count],
      ['Missing original documents',r.cohort_missing_document_count],
      ['Operations not established',r.cohort_unestablished_operation_count],
      ['Local references needing review',r.cohort_local_reference_review_count]
    ]),
    node('p','A different earlier baseline is not proof of an agent-caused transition. A state already satisfied before the selected attempt is not evidence of successful execution. Unavailable or stale evidence is unresolved, not a successful grade.'),
    node('p','Original acceptance source-check pin: '+r.source_check_file_sha256),
    node('p','Inspection pin: '+r.inspection_sha256),
    node('p','No grade applied. No permission, deployment, independent business outcome or causal attribution established.'));
}
export function mountSourceInspection(host,{download}){
  const panel=box('Source outcome evidence custodian (unblinded)');
  panel.id='owgSourceOutcomeInspection';
  panel.append(node('p','Use the existing project source-check export and source cohort review workflow to collect and reconcile source evidence under the company’s approved access. This local workspace binds the original export to the prospective study acceptance item. It does not access providers or replace independent grading.'),
    node('p','The project/record identifiers can reveal treatment. Keep this unblinded role and original files separate from the independent blinded grader. Use distinct authorized sessions. Never load the private delivery mapping.'));
  const item=select([['','Load a blinded delivery packet first']],'');
  const caseId=input('','case_...',69);
  const sourceFile=chooseFile('Original project source-check export');
  const declarationFile=chooseFile('Original private source cohort declaration');
  const reportFile=chooseFile('Original source cohort review report');
  const reportPin=input('','Independently retained canonical review SHA-256',64);
  const baselineFile=chooseFile('Original frozen source-state receipt (optional)');
  const confirm=check(),run=button('Inspect exact source evidence'),save=button('Download minimized source inspection receipt'),
    clear=button('Clear source evidence selection'),message=status('Load the existing blinded delivery reviewer packet.'),output=node('div');
  let packet=null,packetPin=null,result=null,generation=0,busy=false,disposed=false;
  const fields=[caseId,sourceFile.control,declarationFile.control,reportFile.control,reportPin,baselineFile.control];
  function refresh(){
    item.disabled=disposed||busy||!packet;
    for(const f of fields)f.disabled=disposed||busy||!packet;
    confirm.disabled=disposed||busy||!packet;
    run.disabled=disposed||busy||!packet||!item.value||!/^case_[A-Za-z0-9_-]{1,64}$/.test(caseId.value.trim())||
      !sourceFile.control.files?.[0]||!declarationFile.control.files?.[0]||!reportFile.control.files?.[0]||
      !/^[a-f0-9]{64}$/.test(reportPin.value.trim())||!confirm.checked;
    save.disabled=disposed||busy||!result;
    clear.disabled=disposed;
  }
  function invalidate(){
    generation++;result=null;output.replaceChildren();confirm.checked=false;
    message.textContent='Selection changed. Recompute the exact source evidence.';
    refresh();
  }
  function clearInputs(){
    for(const f of fields)f.value='';
    item.value='';invalidate();
  }
  function choices(){
    item.replaceChildren();
    const empty=node('option',packet?'Select an exact blind item':'Load a blinded delivery packet first');
    empty.value='';item.append(empty);
    if(packet)for(const row of packet.items){
      const o=node('option',row.blind_id);o.value=row.blind_id;item.append(o);
    }
    clearInputs();showExpected();
  }
  const expected=node('div');
  const loaded=pinnedFile('Original blinded delivery reviewer packet',{
    verify:inspectPacket,
    onLoad:(v,h)=>{if(disposed)return;packet=v;packetPin=h;choices();message.textContent='Exact delivery packet loaded. Select the original source evidence for one blind item.';},
    onInvalidate:()=>{packet=null;packetPin=null;choices();}
  });
  function showExpected(){
    expected.replaceChildren();
    const selected=packet?.items.find(i=>i.blind_id===item.value);
    if(selected)expected.append(node('p','Expected original source-check file SHA-256: '+selected.artifact_pins.source_check_sha256),
      node('p','Expected frozen source-state file SHA-256: '+selected.artifact_pins.source_state_sha256));
  }
  item.onchange=()=>{clearInputsExceptItem();showExpected();};
  function clearInputsExceptItem(){
    for(const f of fields)f.value='';
    invalidate();
  }
  for(const f of fields){
    if(f.type==='file')f.onchange=invalidate;
    else f.oninput=invalidate;
  }
  confirm.onchange=refresh;
  clear.onclick=()=>{loaded.clear();packet=null;packetPin=null;choices();showExpected();message.textContent='Local source evidence cleared.';};
  run.onclick=async()=>{
    if(run.disabled)return;
    const ticket=++generation,localPacket=packet,localPin=packetPin;
    const spec={packet:localPacket,packetPin:localPin,blindId:item.value,caseId:caseId.value.trim(),
      sourceFile:sourceFile.control.files[0],declarationFile:declarationFile.control.files[0],reportFile:reportFile.control.files[0],
      reportPin:reportPin.value.trim(),baselineFile:baselineFile.control.files?.[0]||null,confirmed:true};
    busy=true;result=null;output.replaceChildren();refresh();
    message.textContent='Recomputing local source artifact lineage and retained cohort review.';
    try{
      const checked=await source.inspectLocalSourceEvidence(spec);
      if(disposed||ticket!==generation||packet!==localPacket)return;
      result=checked;render(output,checked);message.textContent='Exact source evidence inspection completed. Source outcome grading remains independent.';
    }catch(_){
      if(!disposed&&ticket===generation)message.textContent='Source evidence inspection refused. Check the original files, exact case selection, packet pins and independently retained cohort review pin.';
    }finally{
      if(!disposed){busy=false;confirm.checked=false;refresh();}
    }
  };
  save.onclick=()=>{if(!save.disabled&&result)downloadJson(download,'owg-source-outcome-inspection.json',result);};
  panel.append(loaded.host,field('Exact blind item ID',item),expected,field('Declared source cohort case ID',caseId),
    sourceFile.host,declarationFile.host,reportFile.host,field('Independently retained cohort review pin',reportPin),
    baselineFile.host,node('p','Supply the baseline only if the existing frozen source-state artifact is the exact current-state receipt for this case. If the study freezes a broader source artifact, leave this optional comparison unavailable; do not replace the frozen file.'),
    field('I am authorized to inspect the exact local source artifacts and understand this does not establish a business outcome.',confirm),
    run,clear,message,output,save);
  host.append(panel);refresh();
  return {clear(){
    disposed=true;generation++;result=null;packet=null;packetPin=null;loaded.clear();clearInputs();showExpected();refresh();
  }};
}
