/* Local measurement inventory creation and independent evidence inspection. */
import * as measurement from './implementation_delivery_measurement.js';
import * as session from './implementation_delivery_session.js';
import * as study from './implementation_delivery_study.js';
import {node,box,button,check,field,status,select,fileInput,pinnedFile,table,downloadJson,clone} from './implementation_delivery_ui_common.js';

const KIND={
  attempt:'Implementation attempts and dispositions',
  labor:'Human labor intervals',
  nonlabor:'Unit-specific nonlabor expenses',
  shared_nonlabor:'Once-per-arm shared expenses'
};
const STATE={
  not_declared_complete:'Completeness not declared',
  original_not_supplied:'Original inventory not supplied',
  exact_uninterpreted_inventory:'Exact original bytes; format not structurally interpreted',
  standard_inventory_mismatch:'Standard inventory differs from frozen retained rows',
  standard_inventory_matches:'Exact standard inventory matches frozen retained rows'
};
const SOURCE={
  no_source_pin:'No original source pin retained',
  original_not_supplied:'Original source file not supplied',
  exact_bytes_match:'Exact original source bytes match'
};
const BASES=['billed','allocated','estimated','declared_zero'];
const human=v=>v.replaceAll('_',' ');
const scopeLabel=sc=>KIND[sc.kind]+' · '+(sc.unit_id||'Shared')+' / '+sc.arm;

export function mountMeasurementInventoryExport(host,{basis,reviewPin,protocol,getDraft,applyDraft,download}){
  const panel=box('Prepare exact measurement inventory evidence');
  panel.append(node('p','Use this optional standard inventory instead of a manually hashed external inventory. It records exact retained draft rows, including missing planned opportunities, without certifying completeness, actual work or billing. Declare a unit observation window closed before marking an inventory complete. Once-per-arm shared expense inventory is separate.'));
  const scopes=[...basis.plan.units.flatMap(u=>study.ARMS.flatMap(arm=>measurement.KINDS.filter(k=>k!=='shared_nonlabor').map(kind=>({kind,unit_id:u.unit_id,arm})))),
    ...study.ARMS.map(arm=>({kind:'shared_nonlabor',unit_id:null,arm}))];
  const choose=select(scopes.map((sc,i)=>[i,scopeLabel(sc)]),0);
  const confirm=check(),prepare=button('Prepare exact retained measurement inventory'),
    save=button('Download PRIVATE exact measurement inventory'),
    attach=button('Declare complete using this exact downloaded inventory pin'),
    retained=check(),message=status('Select the measurement scope and explicitly confirm the retained inventory.'),
    result=node('div');
  let generation=0,busy=false,prepared=null,downloadRequested=false,snapshot=null;
  function refresh(){
    prepare.disabled=busy||!confirm.checked||!scopes[Number(choose.value)];
    save.disabled=busy||!prepared;
    retained.disabled=busy||!prepared||!downloadRequested;
    attach.disabled=busy||!prepared||!downloadRequested||!retained.checked;
    choose.disabled=busy;confirm.disabled=busy;
  }
  function invalidate(){
    generation++;prepared=null;snapshot=null;downloadRequested=false;
    confirm.checked=false;retained.checked=false;result.replaceChildren();
    message.textContent='Selection changed; prepare the exact inventory again.';refresh();
  }
  choose.onchange=invalidate;confirm.onchange=refresh;retained.onchange=refresh;
  prepare.onclick=async()=>{
    if(prepare.disabled)return;
    const ticket=++generation,scope=scopes[Number(choose.value)];
    busy=true;prepared=null;downloadRequested=false;retained.checked=false;result.replaceChildren();refresh();
    try{
      const draft=getDraft(),frozen=study.canonical(draft);
      const data=await measurement.prepareDraftInventory({basis,reviewPin,protocol,protocolPin:protocol.protocol_sha256,
        draft,scope,confirmed:true});
      if(ticket!==generation)return;
      if(study.canonical(getDraft())!==frozen)throw Error('Draft changed during inventory preparation.');
      prepared=data;snapshot=frozen;
      result.append(node('p','Exact retained inventory: '+scopeLabel(scope)),
        node('p','Canonical inventory pin: '+data.inventory_sha256),
        node('p','Exact inventory file byte pin: '+data.file_sha256),
        node('p','Retained row count: '+data.document.rows.length),
        node('p','Download and independently retain the exact file before using its byte pin.'));
      message.textContent='Exact measurement inventory prepared; no completeness flag changed.';
    }catch(_){if(ticket===generation)message.textContent='Inventory preparation refused. Validate the existing draft rows and close the selected observation window first.';}
    finally{busy=false;confirm.checked=false;refresh();}
  };
  save.onclick=()=>{
    if(save.disabled)return;
    try{
      if(study.canonical(getDraft())!==snapshot){invalidate();message.textContent='Draft changed; prepare the inventory again.';return;}
      downloadJson(download,'owg-PRIVATE-measurement-'+prepared.scope.kind+'-inventory.json',prepared.document);
      downloadRequested=true;retained.checked=false;message.textContent='Download requested. Independently retain the exact file and its byte pin.';refresh();
    }catch(_){message.textContent='Inventory download refused.';}
  };
  attach.onclick=async()=>{
    if(attach.disabled)return;
    const data=prepared,ticket=++generation;
    busy=true;refresh();
    try{
      const draft=getDraft(),frozen=study.canonical(draft);
      if(frozen!==snapshot)throw Error('Draft changed.');
      await measurement.verifyDraftInventory(data,{basis,reviewPin,protocol,protocolPin:protocol.protocol_sha256,draft,scope:data.scope});
      if(ticket!==generation||study.canonical(getDraft())!==frozen)return;
      const updated=measurement.attachInventoryPin(draft,data.scope,basis.plan,data.file_sha256,true);
      applyDraft(updated);invalidate();
      message.textContent='Selected completeness declaration now references the exact retained inventory file. Freeze the updated ledger separately.';
    }catch(_){if(ticket===generation)message.textContent='Inventory attachment refused. Reprepare if the draft changed.';}
    finally{busy=false;retained.checked=false;refresh();}
  };
  panel.append(field('Exact measurement inventory scope',choose),
    field('I explicitly want to prepare the retained rows for this exact scope; completeness is my separate declaration.',confirm),
    prepare,result,save,field('I retained the exact downloaded original inventory file and declare the full selected inventory complete.',retained),attach,message);
  host.append(panel);refresh();
}

function paginate(host,rows,render){
  const previous=button('Previous page'),next=button('Next page'),label=status(''),content=node('div');
  let all=rows,page=0;
  function draw(){
    const pages=Math.max(1,Math.ceil(all.length/30));
    page=Math.max(0,Math.min(page,pages-1));
    previous.disabled=page===0;next.disabled=page+1>=pages;
    label.textContent=all.length+' matching rows · page '+(page+1)+' of '+pages;
    content.replaceChildren();render(content,all.slice(page*30,(page+1)*30));
  }
  previous.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
  host.append(previous,next,label,content);draw();
  return {setRows(rows){all=rows;page=0;draw();}};
}
function costRows(value){
  const n=value.total.sources.combined_nonlabor,a=value.arms.native.sources.combined_nonlabor,b=value.arms.owg.sources.combined_nonlabor;
  const result=[];
  for(const basis of BASES){
    result.push([human(basis),n.by_basis[basis].declared_minor_units,n.by_basis[basis].original_matched_minor_units,
      a.by_basis[basis].declared_minor_units,a.by_basis[basis].original_matched_minor_units,
      b.by_basis[basis].declared_minor_units,b.by_basis[basis].original_matched_minor_units]);
  }
  return result;
}
function render(host,value){
  host.replaceChildren();
  const total=value.total,a=value.arms.native,b=value.arms.owg;
  host.append(node('h3','Exact retained measurement inventory inspection'),
    node('p','The existing declared economic comparison is unchanged. An exact inventory/receipt byte match is not proof of actual work, invoice truth, allocation correctness, completeness or realized savings.'),
    node('p','Measurement inspection pin: '+value.inspection_sha256),
    node('p','Original delivery report pin: '+value.delivery_report_sha256),
    table(['Retained inventory status','Entire study','Native AI','AI + OWG'],
      Object.keys(STATE).map(k=>[STATE[k],total.inventory.status_counts[k],a.inventory.status_counts[k],b.inventory.status_counts[k]])),
    table(['Original evidence coverage','Entire study','Native AI','AI + OWG'],[
      ['Retained labor minutes',total.sources.labor.declared_minutes,a.sources.labor.declared_minutes,b.sources.labor.declared_minutes],
      ['Labor minutes with exact original source bytes',total.sources.labor.original_matched_minutes,a.sources.labor.original_matched_minutes,b.sources.labor.original_matched_minutes],
      ['Variable nonlabor total',total.sources.variable_nonlabor.declared_minor_units,a.sources.variable_nonlabor.declared_minor_units,b.sources.variable_nonlabor.declared_minor_units],
      ['Shared nonlabor total (once per arm)',total.sources.shared_nonlabor.declared_minor_units,a.sources.shared_nonlabor.declared_minor_units,b.sources.shared_nonlabor.declared_minor_units]
    ]),
    node('p','All nonlabor amounts below are '+value.currency+' minor units. Billed, allocated, estimated and declared-zero amounts are kept separate.'),
    table(['Cost basis','All declared','All original matched','Native declared','Native original matched','OWG declared','OWG original matched'],costRows(value)));
  const scopes=box('Exact frozen measurement scopes'),kind=select([['','All scope kinds'],...measurement.KINDS.map(k=>[k,KIND[k]])],''),
    disposition=select([['','All inventory statuses'],...Object.entries(STATE)],''),scopeArea=node('div');
  const pages=paginate(scopeArea,value.scopes,(target,rows)=>target.append(table(
    ['Scope','Complete declared','Retained inventory status','Frozen file pin','Expected standard pin'],
    rows.map(r=>[scopeLabel(r.scope),r.complete_declared?'Yes':'No',STATE[r.inspection_status],
      r.frozen_inventory_file_sha256||'None',r.expected_standard_inventory_sha256]))));
  function filterScopes(){pages.setRows(value.scopes.filter(r=>(!kind.value||r.scope.kind===kind.value)&&(!disposition.value||r.inspection_status===disposition.value)));}
  kind.onchange=disposition.onchange=filterScopes;scopes.append(field('Inventory kind',kind),field('Inventory inspection status',disposition),scopeArea);host.append(scopes);
  const sources=box('Exact original labor and cost source coverage'),sourceKind=select([['','All original evidence kinds'],...measurement.KINDS.filter(k=>k!=='attempt').map(k=>[k,KIND[k]])],''),
    sourceState=select([['','All original evidence statuses'],...Object.entries(SOURCE)],''),sourceArea=node('div');
  const sourcePages=paginate(sourceArea,value.source_rows,(target,rows)=>target.append(table(
    ['Exact retained row','Scope','Original status','Minutes','Minor units','Basis','Original pin'],
    rows.map(r=>[r.row_id,scopeLabel(r.scope),SOURCE[r.status],r.minutes??'—',r.minor_units??'—',r.basis||'—',r.source_file_sha256||'None']))));
  function filterSources(){sourcePages.setRows(value.source_rows.filter(r=>(!sourceKind.value||r.kind===sourceKind.value)&&(!sourceState.value||r.status===sourceState.value)));}
  sourceKind.onchange=sourceState.onchange=filterSources;
  sources.append(field('Original evidence kind',sourceKind),field('Original file coverage status',sourceState),sourceArea);host.append(sources);
  const reused=box('Repeated original source files across retained rows'),repeatArea=node('div');
  reused.append(node('p',value.repeated_source_artifacts.length+' repeated exact source file groups. A reused invoice or timesheet may be legitimate; review allocations independently. No duplicate charge or time is automatically asserted.'));
  paginate(repeatArea,value.repeated_source_artifacts,(target,rows)=>target.append(table(['Exact source pin','Retained rows'],rows.map(r=>[
    r.source_file_sha256,r.rows.map(x=>scopeLabel(x.scope)+' / '+x.row_id).join(', ')
  ]))));
  reused.append(repeatArea);host.append(reused);
}

export function mountMeasurementInspection(host,{download}){
  const panel=box('Private retained measurement evidence custodian');
  panel.id='owgImplementationMeasurementInspection';
  panel.append(node('p','Use the exact original private frozen study checkpoint. Supply original inventory files and optional labor/cost source files. The browser hashes exact original bytes; filenames are not identity. Other external inventory formats are retained as exact uninterpreted evidence, not treated as standard verified rows.'),
    node('p','Private study and financial evidence can reveal identities and treatment. Keep this workspace separate from blinded graders. No files are sent to a provider, server or model.'));
  const inventory=fileInput();inventory.multiple=true;
  const sources=fileInput();sources.multiple=true;
  const confirm=check(),run=button('Inspect exact frozen measurement evidence'),
    saveConfirm=check(),save=button('Download PRIVATE measurement inspection'),clear=button('Clear local measurement inspection'),
    message=status('Load the original private study checkpoint.'),output=node('div');
  let checkpoint=null,checkpointPin=null,result=null,inputs=null,generation=0,busy=false,disposed=false;
  function refresh(){
    if(disposed)return;
    inventory.disabled=sources.disabled=busy||!checkpoint;
    run.disabled=busy||!checkpoint||!confirm.checked;
    confirm.disabled=busy||!checkpoint;saveConfirm.disabled=busy||!result;
    save.disabled=busy||!result||!saveConfirm.checked;
  }
  function invalidate(){
    generation++;result=null;inputs=null;output.replaceChildren();confirm.checked=false;saveConfirm.checked=false;
    message.textContent='Selection changed. Recompute the exact frozen measurement inspection.';refresh();
  }
  const loaded=pinnedFile('Original PRIVATE frozen study checkpoint',{
    verify:async(v,h)=>{
      const restored=await session.restore(v,h,true);
      if(restored.derived.stage!=='report')throw Error('Freeze the complete existing delivery ledger first.');
    },onLoad:(v,h)=>{if(!disposed){checkpoint=v;checkpointPin=h;inventory.value=sources.value='';invalidate();message.textContent='Exact frozen study checkpoint loaded.';}},
    onInvalidate:()=>{checkpoint=null;checkpointPin=null;inventory.value=sources.value='';invalidate();}
  });
  inventory.onchange=sources.onchange=invalidate;confirm.onchange=saveConfirm.onchange=refresh;
  clear.onclick=()=>{loaded.clear();checkpoint=null;checkpointPin=null;inventory.value=sources.value='';invalidate();message.textContent='Local measurement inspection cleared.';};
  run.onclick=async()=>{
    if(run.disabled)return;
    const ticket=++generation,local={studyCheckpoint:checkpoint,studyCheckpointPin:checkpointPin,
      inventoryFiles:Array.from(inventory.files||[]),sourceFiles:Array.from(sources.files||[])};
    busy=true;result=null;inputs=null;output.replaceChildren();refresh();
    try{
      const value=await measurement.inspectMeasurement({...local,confirmed:true});
      if(disposed||ticket!==generation)return;
      result=value;inputs=local;render(output,value);message.textContent='Exact retained measurement evidence inspected. Original delivery report remains unchanged.';
    }catch(_){if(!disposed&&ticket===generation)message.textContent='Measurement inspection refused. Check original independently frozen pins, duplicate files, scope and local byte budgets.';}
    finally{if(!disposed){busy=false;confirm.checked=false;refresh();}}
  };
  save.onclick=async()=>{
    if(save.disabled)return;
    const ticket=++generation,current=result,local=inputs;
    busy=true;refresh();
    try{
      await measurement.verifyMeasurement(current,current.inspection_sha256,local);
      if(disposed||ticket!==generation||result!==current)return;
      downloadJson(download,'owg-PRIVATE-measurement-inspection.json',current);
      message.textContent='Private measurement inspection exported. Retain its exact canonical pin independently: '+current.inspection_sha256;
    }catch(_){if(!disposed&&ticket===generation)message.textContent='Measurement export refused; reselect exact originals and recompute.';}
    finally{if(!disposed){busy=false;saveConfirm.checked=false;refresh();}}
  };
  panel.append(loaded.host,field('Original frozen measurement inventory files (optional)',inventory),
    field('Original labor and cost source files (optional)',sources),
    field('I am authorized to inspect the exact retained local measurement artifacts without changing grades or financial declarations.',confirm),
    run,clear,message,output,field('I explicitly authorize retaining this PRIVATE measurement inspection.',saveConfirm),save);
  host.append(panel);refresh();
  return {clear(){
    disposed=true;generation++;checkpoint=null;checkpointPin=null;result=null;inputs=null;loaded.clear();
    inventory.value=sources.value='';output.replaceChildren();
  }};
}
