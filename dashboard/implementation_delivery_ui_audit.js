/* Private whole-study evidence audit role. No changes to the existing study.
 * In-memory state is explicitly cleared on input changes and role switches.
 * Every export is tied to a freshly validated, exact original input snapshot.
 */
import * as session from './implementation_delivery_session.js';
import * as audit from './implementation_delivery_audit.js';
import * as intake from './implementation_delivery_audit_intake.js';
import {mountArchiveIntake,mountCustodyIntake,mountBatchIntake} from './implementation_delivery_ui_audit_intake.js';
import {renderAuditReport,mountRemediation} from './implementation_delivery_ui_audit_report.js';
import {node,box,button,check,field,status,select,pinnedFile,table,downloadJson,clone} from './implementation_delivery_ui_common.js';

function short(pin){return pin?pin.slice(0,12)+'…':'Not retained';}
export function mountDeliveryAudit(host,{download}){
  const panel=box('Private whole-study evidence audit');
  panel.id='owgImplementationDeliveryAudit';
  panel.append(node('p','Reconcile every retained implementation attempt against original independent delivery review documents and available custody receipts. The exact frozen study checkpoint defines the complete declared population, including unreviewed and unattempted opportunities. This private role contains truth, operator and treatment mapping information; never use it in a blinded reviewer session.'),
    node('p','Nothing is sent to a model or provider. This audit cannot verify artifact origin, completeness of real-world observation, reviewer independence, business outcomes, causal effects or deployment authorization.'));
  const inputsHost=node('div'),collectionHost=node('div'),reportHost=node('div'),remediationHost=node('div');
  const message=status('Load the exact frozen private study checkpoint.'),
    run=button('Recompute whole-study evidence audit'),confirm=check(),clear=button('Clear private audit workspace');
  const exportPanel=box('Export private audit or minimized management brief');
  const privateConfirm=check(),briefConfirm=check(),save=button('Download PRIVATE whole-study audit'),
    saveCheckpoint=button('Download PRIVATE resumable audit checkpoint'),
    saveInventory=button('Download PRIVATE retained-pin inventory'),
    saveBrief=button('Download minimized management brief'),exportMessage=status('');
  let checkpoint=null,checkpointPin=null,archives=[],custody=[],result=null,inputs=null,generation=0,busy=false,disposed=false,
    archiveEditor=null,custodyEditor=null,batchEditor=null,remediationEditor=null;
  function refresh(){
    if(disposed)return;
    const valid=!!checkpoint;
    run.disabled=busy||!valid||!confirm.checked;
    confirm.disabled=busy||!valid;
    save.disabled=saveCheckpoint.disabled=saveInventory.disabled=busy||!result||!privateConfirm.checked;
    saveBrief.disabled=busy||!result||!briefConfirm.checked;
    privateConfirm.disabled=briefConfirm.disabled=busy||!result;
    clear.disabled=false;
  }
  function invalidate(){
    generation++;result=null;inputs=null;reportHost.replaceChildren();
    remediationEditor?.clear();remediationEditor=null;remediationHost.replaceChildren();
    confirm.checked=false;privateConfirm.checked=false;briefConfirm.checked=false;
    exportMessage.textContent='';message.textContent='Private inputs changed. Recompute the exact audit.';
    refresh();
  }
  function snapshot(){
    if(!checkpoint)throw Error('Load the frozen study checkpoint.');
    return {studyCheckpoint:clone(checkpoint),studyCheckpointPin:checkpointPin,archives:clone(archives),custody:clone(custody)};
  }
  function mutate(fn){
    if(disposed||busy||!checkpoint)throw Error('Private audit collection is not available.');
    fn();invalidate();drawCollection();
  }
  function existing(pin){return archives.find(a=>a.packet_pin===pin)||null;}
  function existingCustody(pin,blind){return custody.find(c=>c.packet_pin===pin&&c.blind_id===blind)||null;}
  function resetEditors(){
    archiveEditor?.clear();custodyEditor?.clear();batchEditor?.clear();
    archiveEditor=custodyEditor=batchEditor=null;inputsHost.replaceChildren();
  }
  function buildEditors(){
    resetEditors();
    if(!checkpoint)return;
    archiveEditor=mountArchiveIntake(inputsHost,{download,existing,add:a=>{
      mutate(()=>{
        if(archives.length>=audit.MAX_ARCHIVES||existing(a.packet_pin))throw Error('Duplicate or excessive archive inventory.');
        archives.push(clone(a));
      });
      custodyEditor?.refresh();
    }});
    custodyEditor=mountCustodyIntake(inputsHost,{archives:()=>archives,existing:existingCustody,add:c=>{
      mutate(()=>{
        if(custody.length>=audit.MAX_ITEMS||existingCustody(c.packet_pin,c.blind_id))throw Error('Duplicate or excessive custody inventory.');
        custody.push(clone(c));
      });
    }});
    batchEditor=mountBatchIntake(inputsHost,{download,replace:(a,c)=>{
      mutate(()=>{archives=clone(a);custody=clone(c);});custodyEditor?.refresh();
    }});
  }
  function removeArchive(pin){
    mutate(()=>{
      archives=archives.filter(a=>a.packet_pin!==pin);
      custody=custody.filter(c=>c.packet_pin!==pin);
    });
    custodyEditor?.refresh();
  }
  function drawCollection(){
    collectionHost.replaceChildren();
    if(!checkpoint)return;
    const collection=box('Retained private audit input collection');
    collection.append(node('p',archives.length+' original review archives / '+custody.length+' custody selections retained in this tab. The frozen ledger, not this collection, defines the complete population. An empty collection is allowed and exposes missing review archives.'));
    const selectArchive=select([['','Select a retained review archive'],...archives.map(a=>[a.packet_pin,short(a.packet_pin)+' · '+a.packet.items.length+' items'])],'');
    const details=node('div'),remove=button('Remove selected archive and its custody'),removeConfirm=check();
    remove.disabled=true;
    function selected(){
      details.replaceChildren();removeConfirm.checked=false;remove.disabled=true;
      const a=existing(selectArchive.value);
      if(!a)return;
      const members=custody.filter(c=>c.packet_pin===a.packet_pin);
      details.append(node('p','Packet: '+a.packet_pin),node('p','Private mapping: '+a.key_pin),
        node('p','Independent grade return: '+(a.return_pin||'Not retained')),
        node('p','Custody selections: '+members.length));
      const choice=select([['','Select retained custody item'],...members.map(c=>[c.blind_id,c.blind_id])],''),
        deleteCustody=button('Remove selected custody'),confirmCustody=check(),custodyDetails=node('div');
      function drawCustody(){
        custodyDetails.replaceChildren();confirmCustody.checked=false;deleteCustody.disabled=true;
        const c=existingCustody(a.packet_pin,choice.value);if(!c)return;
        custodyDetails.append(node('p','Native inspection: '+(c.native?.receipt_pin||'Not retained')),
          node('p','Native binding: '+(c.native?.binding_pin||'Not retained')),
          node('p','Source inspection: '+(c.source?.receipt_pin||'Not retained')));
      }
      choice.onchange=drawCustody;
      confirmCustody.onchange=()=>{deleteCustody.disabled=!choice.value||!confirmCustody.checked;};
      deleteCustody.onclick=()=>{
        if(deleteCustody.disabled)return;
        try{mutate(()=>{custody=custody.filter(c=>!(c.packet_pin===a.packet_pin&&c.blind_id===choice.value));});}
        catch(_){message.textContent='Custody removal refused while another local audit is running.';}
      };
      details.append(field('Retained custody item',choice),custodyDetails,
        field('Remove this custody selection from the private audit collection only.',confirmCustody),deleteCustody);drawCustody();
    }
    selectArchive.onchange=selected;removeConfirm.onchange=()=>{remove.disabled=!selectArchive.value||!removeConfirm.checked;};
    remove.onclick=()=>{
      if(remove.disabled)return;
      try{removeArchive(selectArchive.value);}catch(_){message.textContent='Archive removal refused while another local audit is running.';}
    };
    collection.append(field('Retained private review archive',selectArchive),details,
      field('I intend to remove the selected archive and all of its custody selections from this audit collection.',removeConfirm),remove);
    collectionHost.append(collection);
  }
  function installStudy(v,h){
    checkpoint=v;checkpointPin=h;archives=[];custody=[];
    invalidate();buildEditors();drawCollection();
    message.textContent='Exact frozen study checkpoint loaded. Add original review archives or audit the missing coverage.';
  }
  function clearStudy(){
    checkpoint=null;checkpointPin=null;archives=[];custody=[];
    invalidate();resetEditors();drawCollection();
  }
  const studyFile=pinnedFile('Original PRIVATE frozen study checkpoint',{
    verify:async(v,h)=>{
      const restored=await session.restore(v,h,true);
      if(restored.derived.stage!=='report')throw Error('Freeze the complete existing delivery ledger first.');
    },onLoad:(v,h)=>{if(!disposed)installStudy(v,h);},
    onInvalidate:()=>{if(!disposed)clearStudy();}
  });
  const restorePanel=box('Restore an existing private audit collection');
  const restoreConfirm=check(),restoreMessage=status('Restore only if you intend to replace this entire private audit collection.');
  let restoreToken=0;
  restoreConfirm.onchange=()=>{restoreToken++;};
  const restoreFile=pinnedFile('Original PRIVATE audit checkpoint',{
    verify:async(v,h)=>{
      if(!restoreConfirm.checked||busy)throw Error('Explicit replacement confirmation required.');
      await audit.restoreAuditCheckpoint(v,h,true);
    },
    onLoad:async(v,h)=>{
      const ticket=++restoreToken,selectionGeneration=generation;
      if(disposed||!restoreConfirm.checked||busy)return;
      busy=true;refresh();
      try{
        const restored=await audit.restoreAuditCheckpoint(v,h,true);
        if(disposed||ticket!==restoreToken||selectionGeneration!==generation||!restoreConfirm.checked)return;
        studyFile.clear();
        checkpoint=restored.inputs.studyCheckpoint;checkpointPin=restored.inputs.studyCheckpointPin;
        archives=restored.inputs.archives;custody=restored.inputs.custody;
        invalidate();buildEditors();drawCollection();
        inputs=restored.inputs;result=restored.audit;showResult();
        restoreMessage.textContent='Exact private audit checkpoint restored and fully recomputed. No approval restored.';
      }catch(_){if(!disposed&&ticket===restoreToken)restoreMessage.textContent='Private audit checkpoint restore refused.';}
      finally{if(!disposed){busy=false;restoreConfirm.checked=false;refresh();}}
    },
    onInvalidate:()=>{restoreToken++;}
  });
  restorePanel.append(field('I intend to replace the current private audit workspace with the exact selected audit checkpoint.',restoreConfirm),
    restoreFile.host,restoreMessage);
  function showResult(){
    renderAuditReport(reportHost,result);
    remediationEditor?.clear();remediationHost.replaceChildren();
    remediationEditor=mountRemediation(remediationHost,{inputs,download});
    confirm.checked=false;privateConfirm.checked=false;briefConfirm.checked=false;
    message.textContent='Exact private whole-study audit recomputed. Original grades and delivery report are unchanged.';
    refresh();
  }
  confirm.onchange=refresh;privateConfirm.onchange=refresh;briefConfirm.onchange=refresh;
  run.onclick=async()=>{
    if(run.disabled)return;
    const ticket=++generation,local=snapshot();
    busy=true;refresh();message.textContent='Recomputing the frozen study and original delivery review lineage.';
    try{
      const checked=await audit.auditStudy({...local,confirmed:true});
      if(disposed||ticket!==generation)return;
      inputs=local;result=checked;showResult();
    }catch(_){
      if(!disposed&&ticket===generation){
        result=null;inputs=null;reportHost.replaceChildren();remediationEditor?.clear();remediationEditor=null;remediationHost.replaceChildren();
        message.textContent='Whole-study audit refused. Check exact study scope, original archive lineage, candidate/attempt identity and custody pins.';
      }
    }finally{if(!disposed){busy=false;confirm.checked=false;refresh();}}
  };
  async function exportResult(kind){
    if(disposed||busy||!result||!inputs)return;
    if(kind==='brief'?!briefConfirm.checked:!privateConfirm.checked)return;
    const ticket=++generation,local=inputs,current=result;
    busy=true;refresh();
    try{
      let document,name,pin;
      if(kind==='audit'){
        await audit.verifyAudit(current,current.audit_sha256,local);
        document=current;name='owg-PRIVATE-implementation-delivery-audit.json';pin=current.audit_sha256;
      }else if(kind==='checkpoint'){
        document=await audit.makeAuditCheckpoint(local,true);
        name='owg-PRIVATE-implementation-delivery-audit-checkpoint.json';pin=document.checkpoint_sha256;
      }else if(kind==='inventory'){
        document=await intake.inventoryFromArchives(local.archives,local.custody,true);
        name='owg-PRIVATE-implementation-delivery-audit-input-inventory.json';pin=document.inventory_sha256;
      }else{
        document=await audit.makeAuditBrief(local,true);
        name='owg-implementation-delivery-audit-brief.json';pin=document.brief_sha256;
      }
      if(disposed||ticket!==generation||result!==current)return;
      downloadJson(download,name,document);
      exportMessage.textContent='Local export prepared. Retain the canonical pin independently: '+pin;
    }catch(_){if(!disposed&&ticket===generation)exportMessage.textContent='Audit export refused; check the current exact inputs and byte budget.';}
    finally{if(!disposed){busy=false;privateConfirm.checked=false;briefConfirm.checked=false;refresh();}}
  }
  save.onclick=()=>exportResult('audit');saveCheckpoint.onclick=()=>exportResult('checkpoint');
  saveInventory.onclick=()=>exportResult('inventory');saveBrief.onclick=()=>exportResult('brief');
  clear.onclick=()=>{
    restoreToken++;restoreConfirm.checked=false;restoreFile.clear();studyFile.clear();
    clearStudy();message.textContent='Private audit workspace cleared. Previously exported artifacts remain under your control.';
  };
  exportPanel.append(node('p','Private exports contain sensitive study scope or mappings. The management brief omits direct private IDs but retains commercially sensitive arm-level counts and digests. Nothing here authorizes sharing.'),
    field('I explicitly authorize retention of the selected PRIVATE audit export.',privateConfirm),save,saveCheckpoint,saveInventory,
    field('I explicitly authorize retention of the minimized management brief.',briefConfirm),saveBrief,exportMessage);
  panel.append(studyFile.host,restorePanel,inputsHost,collectionHost,
    field('Recompute the complete declared study population and exact retained evidence lineage without changing any grade.',confirm),
    run,clear,message,reportHost,exportPanel,remediationHost);
  host.append(panel);refresh();
  return {clear(){
    disposed=true;generation++;restoreToken++;
    result=null;inputs=null;checkpoint=null;checkpointPin=null;archives=[];custody=[];
    studyFile.clear();restoreFile.clear();resetEditors();remediationEditor?.clear();remediationEditor=null;
    reportHost.replaceChildren();collectionHost.replaceChildren();remediationHost.replaceChildren();
  }};
}
