/* Unblinded local evidence custodian, separate from independent graders. */
import * as inspection from './implementation_delivery_native_inspection.js';
import {inspectPacket} from './implementation_delivery_acceptance.js';
import {node,button,field,select,input,check,status,box,fileInput,table,downloadJson,pinnedFile} from './implementation_delivery_ui_common.js';

const LABELS={
  setup:'Original installed-skill setup receipt',
  skill:'Exact reviewed SKILL.md',
  task:'Exact one-line command file',
  policy:'Original permission review artifact',
  output:'Original final output file'
};
const STATES={
  consistent_retained_observations:'Consistent retained observations (not a passed case)',
  incomplete_observation:'Incomplete observation',
  observed_deviations:'Observed deviations'
};
function pinInput(label){
  const control=input('','Independently retained SHA-256',64);
  return {host:field(label,control),control};
}
function fileField(label,accept=''){
  const control=fileInput(accept);
  return {host:field(label,control),control};
}
function textStatus(value){
  return STATES[value]||'Unknown observation status';
}
function renderInspection(host,result){
  host.replaceChildren();
  host.append(node('h3',textStatus(result.observation_status)),
    node('p','Retained event inventory recomputed. This is not a provider signature, complete audit, permission check, outcome verification, or deployment approval.'),
    table(['Retained observation','Count'],[
      ['Events',result.event_count],
      ['Observed sessions',result.distinct_observed_sessions],
      ['Exact project command expansions',result.matching_project_command_expansions],
      ['Linked tool calls',result.tool_call_counts.linked_calls],
      ['Paired tool success signals',result.tool_call_counts.paired_success_signals],
      ['Tool failure signals',result.tool_call_counts.failure_signals],
      ['Unresolved tool calls',result.tool_call_counts.unresolved_calls]
    ]),
    node('p',result.exact_output_bytes_match_observed_stop?
      'The retained output digest equals the observed Stop message digest. Original output byte coverage is shown separately.':
      'An exact Stop/output digest match was not established.'),
    node('h4','Original artifact coverage'),
    table(['Artifact','Disposition','SHA-256'],result.original_artifacts.map(a=>[
      LABELS[a.artifact],a.status==='exact_bytes_match'?'Exact supplied bytes match':a.status==='not_supplied'?'Original not supplied':'No retained pin',
      a.sha256||'Unknown'
    ])),
    node('h4','Coverage gaps'),
    result.coverage_gaps.length?table(['Gap code'],result.coverage_gaps.map(c=>[c])):node('p','No gap identified in the retained events; observation completeness remains unverified.'),
    node('h4','Observed deviations'),
    result.observed_deviations.length?table(['Deviation code'],result.observed_deviations.map(c=>[c])):node('p','No deviation identified in the retained events; permissions and outcomes remain unverified.'),
    node('h4','Retained event counts'),
    table(['Hook event','Count'],Object.entries(result.event_counts)),
    node('p','Inspection pin: '+result.inspection_sha256),
    node('p','Invocation file pin: '+result.invocation_artifact_file_sha256));
}
export function mountNativeInspection(host,{download}){
  const panel=box('Native invocation evidence custodian (unblinded)');
  panel.id='owgNativeInvocationInspection';
  panel.append(node('p','Use a separate authorized evidence-custodian workspace. The client, skill and execution metadata may reveal treatment. Do not send these artifacts to a blinded grader unless the study permits it. The private coordinator mapping is not needed. All selected files are processed locally; no source or model requests are made.'));
  const mode=select([['individual','Original individual files'],['portable','Minimized portable bundle']],'individual');
  const bundle=fileField('Original minimized observation bundle','.json,application/json'),bundlePin=pinInput('Independently retained bundle pin');
  const plan=fileField('Original plan.json','.json,application/json'),planPin=pinInput('Independently retained plan pin');
  const review=fileField('Original review.json','.json,application/json'),reviewPin=pinInput('Independently retained canonical review pin');
  const reviewFilePin=pinInput('Independently retained invocation file byte pin');
  const events=fileField('Original event JSON files (select all retained files)','.json,application/json');
  events.control.multiple=true;
  const originals=Object.fromEntries(inspection.ORIGINAL_FIELDS.map(k=>[k,fileField(LABELS[k])]));
  const confirm=check(),run=button('Recompute exact native observation'),clear=button('Clear local observation selection'),
    message=status('Select the original observation artifacts and independently retained pins.'),
    output=node('div'),save=button('Download minimized inspection receipt'),bindingHost=node('div');
  const eventCount=status('0 event files selected. An empty inventory is allowed only if the review also records zero events.');
  const originalGroup=box('Optional original artifacts for exact-byte comparison');
  originalGroup.append(node('p','Unavailable originals remain explicitly missing. A mismatched supplied original causes refusal rather than an incomplete or successful match.'));
  for(const k of inspection.ORIGINAL_FIELDS)originalGroup.append(originals[k].host);
  const individualGroup=box('Individual observation files'),bundleGroup=box('Portable observation bundle');
  individualGroup.append(plan.host,review.host,events.host,eventCount);
  bundleGroup.append(node('p','Use the operator’s explicitly exported minimized bundle. Original plan, review and invocation file pins are still required independently.'),bundle.host,bundlePin.host);
  const fields=[mode,bundle.control,bundlePin.control,plan.control,planPin.control,review.control,reviewPin.control,reviewFilePin.control,events.control,...Object.values(originals).map(f=>f.control)];
  let generation=0,busy=false,result=null,disposed=false;
  function refresh(){
    const portable=mode.value==='portable';
    individualGroup.hidden=portable;bundleGroup.hidden=!portable;
    const sourceReady=portable?!!bundle.control.files?.[0]&&/^[a-f0-9]{64}$/.test(bundlePin.control.value.trim()):
      !!plan.control.files?.[0]&&!!review.control.files?.[0];
    run.disabled=disposed||busy||!confirm.checked||!sourceReady||
      ![planPin,reviewPin,reviewFilePin].every(p=>/^[a-f0-9]{64}$/.test(p.control.value.trim()));
    save.disabled=disposed||busy||!result;
    clear.disabled=disposed;
    for(const f of fields)f.disabled=busy||disposed;
    confirm.disabled=busy||disposed;
  }
  let binding=null;
  function clearBinding(){
    binding?.clear();binding=null;bindingHost.replaceChildren();
  }
  function invalidate(){
    generation++;result=null;output.replaceChildren();clearBinding();confirm.checked=false;
    message.textContent='Selection changed. Recompute the exact observation.';
    refresh();
  }
  function updateCount(){
    eventCount.textContent=(events.control.files?.length||0)+' event files selected. An empty inventory is allowed only if the review also records zero events.';
  }
  for(const f of fields){
    if(f.type==='file')f.onchange=()=>{updateCount();invalidate();};
    else f.oninput=invalidate;
  }
  mode.onchange=()=>{
    for(const f of [bundle.control,bundlePin.control,plan.control,review.control,events.control])f.value='';
    updateCount();invalidate();
  };
  confirm.onchange=refresh;
  clear.onclick=()=>{
    for(const f of fields)if(f!==mode)f.value='';
    mode.value='individual';
    updateCount();invalidate();message.textContent='Local observation selection cleared.';
  };
  run.onclick=async()=>{
    if(run.disabled)return;
    const ticket=++generation;
    busy=true;result=null;output.replaceChildren();clearBinding();refresh();
    message.textContent='Recomputing local observation and comparing supplied original bytes.';
    const common={planPin:planPin.control.value.trim(),reviewPin:reviewPin.control.value.trim(),
      reviewFilePin:reviewFilePin.control.value.trim(),
      originalFiles:Object.fromEntries(Object.entries(originals).map(([k,f])=>[k,f.control.files?.[0]||null])),confirmed:true};
    const portable=mode.value==='portable';
    try{
      const envelope=portable?await inspection.inspectPortableObservation({...common,bundleFile:bundle.control.files[0],bundlePin:bundlePin.control.value.trim()}):null;
      const checked=envelope?envelope.inspection:await inspection.inspectLocalObservation({...common,
        planFile:plan.control.files[0],reviewFile:review.control.files[0],eventFiles:Array.from(events.control.files||[])});
      if(ticket!==generation||disposed)return;
      result=checked;renderInspection(output,checked);
      if(envelope)output.append(node('p','Validated portable bundle pin: '+envelope.bundle_sha256),
        node('p','Portable bundle file byte pin: '+envelope.bundle_file_sha256));
      binding=mountBinding(bindingHost,{download,receipt:checked});
      message.textContent='Exact retained observation recomputed. Original coverage, gaps and deviations remain explicit.';
    }catch(_){
      if(ticket===generation&&!disposed)message.textContent='Native observation refused. Check the original files, exact event inventory and independently retained pins.';
    }finally{
      if(!disposed){busy=false;confirm.checked=false;refresh();}
    }
  };
  save.onclick=()=>{
    if(!save.disabled&&result)downloadJson(download,'owg-native-invocation-inspection.json',result);
  };
  panel.append(field('Observation artifact input',mode),individualGroup,bundleGroup,planPin.host,reviewPin.host,reviewFilePin.host,
    originalGroup,field('I am authorized to inspect these local artifacts and understand this does not verify a business outcome.',confirm),
    run,clear,message,output,save,bindingHost);
  host.append(panel);refresh();
  return {clear(){
    disposed=true;generation++;result=null;
    for(const f of fields)f.value='';
    confirm.checked=false;clearBinding();output.replaceChildren();refresh();
  }};
}

function mountBinding(host,{download,receipt}){
  const panel=box('Bind inspection to one existing acceptance item');
  panel.append(node('p','Optional exact item binding for the evidence custodian. Client metadata can unblind the trial. A binding is not a reviewer grade and does not replace the original invocation artifact or independent source verification.'));
  const item=select([['','Load a reviewer packet first']],'');
  const confirm=check(),run=button('Check exact acceptance item binding'),save=button('Download minimized acceptance binding'),
    message=status('Load the existing blinded delivery packet; never load the private mapping.'),output=node('div');
  let packet=null,packetPin=null,value=null,generation=0,busy=false,disposed=false;
  function refresh(){
    item.disabled=disposed||busy||!packet;
    confirm.disabled=disposed||busy||!packet;
    run.disabled=disposed||busy||!packet||!item.value||!confirm.checked;
    save.disabled=disposed||busy||!value;
  }
  function invalidate(){
    generation++;value=null;output.replaceChildren();confirm.checked=false;refresh();
  }
  function choices(){
    item.replaceChildren();
    if(!packet){
      const o=node('option','Load a reviewer packet first');o.value='';item.append(o);
    }else{
      const empty=node('option','Select an exact blind item');empty.value='';item.append(empty);
      for(const row of packet.items){
        const o=node('option',row.blind_id);o.value=row.blind_id;item.append(o);
      }
    }
    item.value='';invalidate();
  }
  const loaded=pinnedFile('Original blinded delivery reviewer packet',{
    verify:inspectPacket,
    onLoad:(v,h)=>{if(disposed)return;packet=v;packetPin=h;choices();message.textContent='Exact reviewer packet retained locally. Select its blind item.';},
    onInvalidate:()=>{packet=null;packetPin=null;choices();}
  });
  item.onchange=()=>{invalidate();message.textContent='Selected item changed; check the binding again.';};
  confirm.onchange=refresh;
  run.onclick=async()=>{
    if(run.disabled)return;
    const ticket=++generation,localPacket=packet,localPin=packetPin,blindId=item.value;
    busy=true;value=null;output.replaceChildren();refresh();
    try{
      const binding=await inspection.bindAcceptanceInspection({receipt,receiptPin:receipt.inspection_sha256,
        packet:localPacket,packetPin:localPin,blindId,confirmed:true});
      if(ticket!==generation||disposed||packet!==localPacket)return;
      value=binding;
      output.append(node('p','Exact invocation, setup, skill and output pins match this acceptance item.'),
        node('p',binding.all_acceptance_invocation_artifacts_matched?
          'All three supplied original setup, skill and output files matched their retained byte pins.':
          'One or more original setup, skill or output files were not supplied; exact original coverage remains incomplete.'),
        node('p','Observation status: '+textStatus(binding.observation_status)),
        node('p','Binding pin: '+binding.binding_sha256),
        node('p','No grade was applied and no execution authorized.'));
      message.textContent='Exact item binding recomputed.';
    }catch(_){
      if(ticket===generation&&!disposed)message.textContent='Binding refused: select the acceptance item that retains the exact invocation, setup, skill and output pins.';
    }finally{
      if(!disposed){busy=false;confirm.checked=false;refresh();}
    }
  };
  save.onclick=()=>{if(!save.disabled&&value)downloadJson(download,'owg-native-acceptance-inspection-binding.json',value);};
  panel.append(loaded.host,field('Exact blind item ID',item),
    field('I am the authorized evidence custodian and will not expose treatment metadata to a blinded grader without approval.',confirm),
    run,message,output,save);host.append(panel);refresh();
  return {clear(){disposed=true;generation++;packet=null;value=null;loaded.clear();output.replaceChildren();refresh();}};
}
