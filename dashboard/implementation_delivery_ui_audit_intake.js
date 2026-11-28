/* Private delivery evidence audit intake.
 * These editors only select and validate original documents. The parent
 * owns the exact audit input collection and invalidates derived reports.
 */
import * as review from './implementation_delivery_acceptance.js';
import * as native from './implementation_delivery_native_inspection.js';
import * as source from './implementation_delivery_source_inspection.js';
import * as audit from './implementation_delivery_audit.js';
import * as intake from './implementation_delivery_audit_intake.js';
import {node,box,button,check,field,status,select,pinnedFile,fileInput,table,downloadJson} from './implementation_delivery_ui_common.js';

function documentState(label,verify,change){
  let value=null,pin=null;
  const control=pinnedFile(label,{verify,
    onLoad:(v,h)=>{value=v;pin=h;change();},
    onInvalidate:()=>{value=null;pin=null;change();}});
  return {host:control.host,clear:control.clear,get value(){return value;},get pin(){return pin;}};
}
function labelPin(p){
  return p?p.slice(0,12)+'…':'None';
}
export function mountArchiveIntake(host,{add,download,existing}){
  const panel=box('Add original delivery review archive');
  panel.append(node('p','Keep original reviewer packet, private mapping and returned independent grades separate from blinded graders. An absent return is allowed and remains explicit. A portable private archive contains the private mapping and must not be sent to a grader.'));
  const mode=select([['original','Three original documents'],['portable','Previously exported private archive']],'original');
  const originals=node('div'),portableHost=node('div'),message=status('Select and validate original documents with independently retained pins.');
  const confirm=check(),accept=button('Add exact review archive'),save=button('Export PRIVATE portable review archive'),clear=button('Clear archive intake');
  let generation=0,busy=false,disposed=false,portable=null;
  function refresh(){
    if(disposed)return;
    const ready=mode.value==='original'?!!packet.value&&!!key.value:!!portable;
    accept.disabled=busy||!ready||!confirm.checked;
    save.disabled=busy||!ready||!confirm.checked||mode.value!=='original';
    mode.disabled=busy;clear.disabled=false;
    originals.hidden=mode.value!=='original';portableHost.hidden=mode.value!=='portable';
  }
  function invalidate(){
    generation++;confirm.checked=false;refresh();
  }
  const packet=documentState('Original blinded delivery packet',review.inspectPacket,()=>{
    returned.clear();invalidate();
  });
  const key=documentState('Original PRIVATE delivery mapping',review.inspectKey,invalidate);
  const returned=documentState('Original independent delivery return (optional)',async(v,h)=>{
    if(!packet.value)throw Error('Load the original review packet first.');
    await review.verifyReturn(packet.value,packet.pin,v,h);
  },invalidate);
  const archive=documentState('Original PRIVATE portable review archive',async(v,h)=>{
    await audit.restoreArchiveDocument(v,h,true);
  },()=>{
    portable=archive.value;invalidate();
  });
  originals.append(packet.host,key.host,returned.host);
  portableHost.append(archive.host);
  function reset(){
    generation++;packet.clear();key.clear();returned.clear();archive.clear();
    portable=null;confirm.checked=false;refresh();
  }
  mode.onchange=()=>{reset();message.textContent='Input mode changed; load the original documents.';};
  confirm.onchange=refresh;
  clear.onclick=()=>{reset();message.textContent='Archive intake cleared.';};
  function current(){
    return {packet:packet.value,packet_pin:packet.pin,key:key.value,key_pin:key.pin,
      returned:returned.value,return_pin:returned.pin};
  }
  async function process(exportOnly){
    if((exportOnly?save:accept).disabled)return;
    const ticket=++generation,selected=mode.value,raw=selected==='portable'?portable:current();
    busy=true;refresh();message.textContent='Validating original delivery review lineage.';
    try{
      const data=selected==='portable'?await audit.restoreArchiveDocument(raw,archive.pin,true):raw;
      await audit.inspectReviewArchive(data);
      if(disposed||ticket!==generation)return;
      if(exportOnly){
        const doc=await audit.makeArchiveDocument(data,true);
        if(disposed||ticket!==generation)return;
        downloadJson(download,'owg-PRIVATE-delivery-review-archive.json',doc);
        message.textContent='Private archive exported. Retain its canonical pin independently: '+doc.archive_sha256;
      }else{
        const prior=existing(data.packet_pin);
        if(prior&&prior.return_pin!==null&&data.return_pin===null)
          throw Error('A retained returned grade cannot be replaced with a missing return. Remove the archive explicitly first.');
        // Existing packet replacement is intentionally not implicit.
        if(prior)throw Error('Packet already retained. Remove its old archive explicitly before replacing it.');
        add(data);reset();message.textContent='Exact review archive added to the private audit collection.';
      }
      confirm.checked=false;
    }catch(_){
      if(!disposed&&ticket===generation)message.textContent='Archive refused. Check original pins, mapping lineage, grade return and duplicate packet selections.';
    }finally{if(!disposed){busy=false;refresh();}}
  }
  accept.onclick=()=>process(false);save.onclick=()=>process(true);
  panel.append(field('Archive input method',mode),originals,portableHost,
    field('I am authorized to retain these private review documents together and will not expose the mapping to blinded reviewers.',confirm),
    accept,save,clear,message);
  host.append(panel);refresh();
  return {clear(){disposed=true;generation++;reset();}};
}

export function mountCustodyIntake(host,{archives,add,existing}){
  const panel=box('Add retained invocation and source custody');
  panel.append(node('p','Use the previously exported minimized native inspection and acceptance binding together, and/or the source inspection receipt. The audit checks exact document lineage; it does not rerun original client/provider checks. Custody can be absent, and the audit reports that gap.'));
  const packetChoice=select([['','Select a retained review archive']],'');
  const itemChoice=select([['','Select a blind item']],'');
  const confirm=check(),accept=button('Add exact custody documents'),clear=button('Clear custody intake'),message=status('Select a retained packet and exact blind item.');
  let busy=false,disposed=false,generation=0;
  function archive(){return archives().find(a=>a.packet_pin===packetChoice.value)||null;}
  function invalidate(){generation++;confirm.checked=false;refresh();}
  const receipt=documentState('Native observation inspection receipt (optional)',native.inspectInspection,()=>{
    binding.clear();invalidate();
  });
  const binding=documentState('Exact native acceptance binding (required with native receipt)',async(v,h)=>{
    const a=archive();
    if(!a||!receipt.value)throw Error('Load the native observation inspection and select its exact packet first.');
    if(v.blind_id!==itemChoice.value)throw Error('Native binding belongs to another selected item.');
    await native.inspectBinding(v,h,receipt.value,receipt.pin,a.packet,a.packet_pin);
  },invalidate);
  const sourceReceipt=documentState('Source outcome inspection receipt (optional)',async(v,h)=>{
    const a=archive();
    if(!a||v.blind_id!==itemChoice.value)throw Error('Source inspection belongs to another selected item.');
    await source.inspectSourceInspection(v,h,a.packet,a.packet_pin);
  },invalidate);
  function refresh(){
    if(disposed)return;
    const completeNative=!!receipt.value&&!!binding.value,partialNative=!!receipt.value!==!!binding.value;
    accept.disabled=busy||!archive()||!itemChoice.value||!confirm.checked||partialNative||(!completeNative&&!sourceReceipt.value);
    packetChoice.disabled=busy;itemChoice.disabled=busy||!archive();confirm.disabled=busy;
  }
  function resetDocs(){
    generation++;receipt.clear();binding.clear();sourceReceipt.clear();confirm.checked=false;refresh();
  }
  function setItems(){
    itemChoice.replaceChildren();
    const empty=node('option','Select an exact blind item');empty.value='';itemChoice.append(empty);
    const a=archive();
    if(a)for(const item of a.packet.items){
      const o=node('option',item.blind_id);o.value=item.blind_id;itemChoice.append(o);
    }
    itemChoice.value='';resetDocs();
  }
  function redraw(){
    const old=packetChoice.value;
    packetChoice.replaceChildren();
    const empty=node('option','Select a retained review archive');empty.value='';packetChoice.append(empty);
    for(const a of archives()){
      const o=node('option',labelPin(a.packet_pin)+' · '+a.packet.items.length+' items');o.value=a.packet_pin;packetChoice.append(o);
    }
    packetChoice.value=archives().some(a=>a.packet_pin===old)?old:'';
    setItems();
  }
  packetChoice.onchange=setItems;itemChoice.onchange=resetDocs;confirm.onchange=refresh;
  clear.onclick=()=>{packetChoice.value='';setItems();message.textContent='Custody intake cleared.';};
  accept.onclick=async()=>{
    if(accept.disabled)return;
    const a=archive(),blind=itemChoice.value,ticket=++generation;
    busy=true;refresh();
    try{
      const n=receipt.value?{receipt:receipt.value,receipt_pin:receipt.pin,binding:binding.value,binding_pin:binding.pin}:null;
      const d=sourceReceipt.value?{receipt:sourceReceipt.value,receipt_pin:sourceReceipt.pin}:null;
      if(n){
        if(n.binding.blind_id!==blind)throw Error('Wrong native item.');
        await native.inspectBinding(n.binding,n.binding_pin,n.receipt,n.receipt_pin,a.packet,a.packet_pin);
      }
      if(d){
        if(d.receipt.blind_id!==blind)throw Error('Wrong source item.');
        await source.inspectSourceInspection(d.receipt,d.receipt_pin,a.packet,a.packet_pin);
      }
      if(disposed||ticket!==generation||archive()!==a||itemChoice.value!==blind)return;
      if(existing(a.packet_pin,blind))throw Error('Custody already retained for this item.');
      add({packet_pin:a.packet_pin,blind_id:blind,native:n,source:d});
      resetDocs();message.textContent='Exact custody documents added. Original provenance and business outcome remain unverified.';
    }catch(_){
      if(!disposed&&ticket===generation)message.textContent='Custody refused. Check the exact item, original receipt/binding pins and duplicate selections.';
    }finally{if(!disposed){busy=false;refresh();}}
  };
  panel.append(field('Retained review packet',packetChoice),field('Exact blind item ID',itemChoice),
    receipt.host,binding.host,sourceReceipt.host,
    field('I am authorized to include these exact retained custody summaries in the private audit.',confirm),
    accept,clear,message);
  host.append(panel);redraw();
  return {refresh:redraw,clear(){disposed=true;generation++;resetDocs();}};
}

export function mountBatchIntake(host,{replace,download}){
  const panel=box('Bulk import independently retained audit files');
  panel.append(node('p','For larger studies, load a previously retained private pin inventory and select all listed JSON artifacts at once. Filenames are not used to establish identity. Missing, duplicate or unlisted artifacts are not silently dropped. This replaces the current archive/custody collection, not the frozen study checkpoint.'));
  const files=fileInput('.json,application/json');files.multiple=true;
  const confirm=check(),inspect=button('Inspect retained file coverage'),apply=button('Replace private audit collection from exact inventory'),
    message=status('Load the independent retained-pin inventory.'),result=node('div');
  let inventory=null,pin=null,coverage=null,generation=0,busy=false,disposed=false;
  function refresh(){
    if(disposed)return;
    files.disabled=busy;confirm.disabled=busy;
    inspect.disabled=busy||!inventory;
    apply.disabled=busy||!inventory||!coverage?.all_documents_present||!confirm.checked;
  }
  function invalidate(){
    generation++;coverage=null;result.replaceChildren();confirm.checked=false;refresh();
  }
  const loaded=pinnedFile('Original PRIVATE audit pin inventory',{verify:intake.inspectInventory,
    onLoad:(v,h)=>{inventory=v;pin=h;files.value='';invalidate();},
    onInvalidate:()=>{inventory=null;pin=null;files.value='';invalidate();}});
  files.onchange=invalidate;confirm.onchange=refresh;
  inspect.onclick=async()=>{
    if(inspect.disabled)return;
    const ticket=++generation,local=inventory,localPin=pin,selected=Array.from(files.files||[]);
    busy=true;refresh();message.textContent='Checking exact independently listed documents.';
    try{
      const v=await intake.inspectFileCoverage(local,localPin,selected);
      if(disposed||ticket!==generation)return;
      coverage=v;result.replaceChildren(node('p',v.matched_count+' / '+v.expected_count+' retained documents matched. '+v.missing_count+' missing.'),
        table(['Artifact type','Independent pin','Selection status'],v.rows.slice(0,100).map(r=>[r.type,r.pin,r.status])));
      if(v.rows.length>100)result.append(node('p','Showing the first 100 rows; complete count remains above.'));
      message.textContent=v.all_documents_present?'Exact declared file inventory is present.':'One or more declared original files are missing.';
    }catch(_){if(!disposed&&ticket===generation){coverage=null;result.replaceChildren();message.textContent='File coverage refused. Check exact independent pins, unlisted documents and duplicates.';}}
    finally{if(!disposed){busy=false;confirm.checked=false;refresh();}}
  };
  apply.onclick=async()=>{
    if(apply.disabled)return;
    const ticket=++generation,local=inventory,localPin=pin,selected=Array.from(files.files||[]);
    busy=true;refresh();
    try{
      const assembled=await intake.assembleAuditInputs(local,localPin,selected,true);
      if(disposed||ticket!==generation)return;
      replace(assembled.archives,assembled.custody);
      message.textContent='Exact archive/custody collection replaced; recompute the whole-study audit.';
      confirm.checked=false;
    }catch(_){if(!disposed&&ticket===generation)message.textContent='Bulk assembly refused. Verify packet/mapping/grade and custody lineage.';}
    finally{if(!disposed){busy=false;refresh();}}
  };
  panel.append(loaded.host,field('Original listed JSON artifacts',files),inspect,result,
    field('I intend to replace the current private archive and custody collection with this exact independently retained file inventory.',confirm),
    apply,message);
  host.append(panel);refresh();
  return {clear(){disposed=true;generation++;inventory=null;pin=null;coverage=null;loaded.clear();files.value='';result.replaceChildren();}};
}
